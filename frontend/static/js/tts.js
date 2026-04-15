class TTSManager {
    constructor() {
        this.audioElements = new Map();
        this.audioCache = new Map();
        this.currentAudio = null;
        this.hasUserInteracted = false;
    }

    init() {
        this.setupInteractionUnlock();
        this.bindSettings();
        this.fetchAvailableLanguages();
        this.fetchAvailableVoices();
    }

    setupInteractionUnlock() {
        const unlock = () => {
            this.hasUserInteracted = true;
        };

        ['click', 'touchstart', 'keydown'].forEach((eventName) => {
            document.addEventListener(eventName, unlock, { once: true });
        });
    }

    bindSettings() {
        const languageSelect = document.getElementById('tts-language');
        const voiceSelect = document.getElementById('tts-voice');
        const speedSlider = document.getElementById('tts-speed');
        const enabledToggle = document.getElementById('tts-enabled');
        const speedValue = document.getElementById('speed-value');

        this.loadSettings();

        if (languageSelect) {
            languageSelect.addEventListener('change', async () => {
                this.saveSettings();
                await this.fetchAvailableVoices();
            });
        }
        if (voiceSelect) {
            voiceSelect.addEventListener('change', () => this.saveSettings());
        }
        if (speedSlider) {
            speedSlider.addEventListener('input', () => {
                if (speedValue) {
                    speedValue.textContent = `${speedSlider.value}x`;
                }
            });
            speedSlider.addEventListener('change', () => this.saveSettings());
        }
        if (enabledToggle) {
            enabledToggle.addEventListener('change', () => this.saveSettings());
        }
    }

    getSettings() {
        return {
            language: document.getElementById('tts-language')?.value || 'zh-cn',
            voice: document.getElementById('tts-voice')?.value || '',
            speed: parseFloat(document.getElementById('tts-speed')?.value || '1.0'),
            enabled: Boolean(document.getElementById('tts-enabled')?.checked)
        };
    }

    loadSettings() {
        const raw = localStorage.getItem('tts-settings');
        if (!raw) {
            return;
        }

        try {
            const settings = JSON.parse(raw);
            if (document.getElementById('tts-language')) {
                document.getElementById('tts-language').value = settings.language || 'zh-cn';
            }
            if (document.getElementById('tts-voice')) {
                document.getElementById('tts-voice').value = settings.voice || '';
            }
            if (document.getElementById('tts-speed')) {
                document.getElementById('tts-speed').value = String(settings.speed || '1.0');
            }
            if (document.getElementById('speed-value')) {
                document.getElementById('speed-value').textContent = `${settings.speed || '1.0'}x`;
            }
            if (document.getElementById('tts-enabled')) {
                document.getElementById('tts-enabled').checked = Boolean(settings.enabled);
            }
        } catch (error) {
            console.warn('Failed to load TTS settings:', error);
        }
    }

    saveSettings() {
        localStorage.setItem('tts-settings', JSON.stringify(this.getSettings()));
    }

    async fetchAvailableLanguages() {
        try {
            const response = await fetch('/api/tts/languages', {
                credentials: 'include'
            });
            if (!response.ok) {
                return;
            }
            const data = await response.json();
            this.populateLanguageOptions(Array.isArray(data.languages) ? data.languages : []);
        } catch (error) {
            console.warn('Failed to load TTS languages:', error);
        }
    }

    async fetchAvailableVoices() {
        try {
            const language = document.getElementById('tts-language')?.value || 'zh-cn';
            const response = await fetch(`/api/tts/voices?language=${encodeURIComponent(language)}`, {
                credentials: 'include'
            });
            if (!response.ok) {
                return;
            }
            const data = await response.json();
            this.populateVoiceOptions(Array.isArray(data.voices) ? data.voices : []);
        } catch (error) {
            console.warn('Failed to load TTS voices:', error);
        }
    }

    populateLanguageOptions(languages) {
        const languageSelect = document.getElementById('tts-language');
        if (!languageSelect) {
            return;
        }

        const current = languageSelect.value;
        languageSelect.innerHTML = '';
        languages.forEach((language) => {
            const option = document.createElement('option');
            option.value = language.code;
            option.textContent = this.getLanguageLabel(language.code, language.name);
            languageSelect.appendChild(option);
        });
        if (current) {
            languageSelect.value = current;
        }
    }

    populateVoiceOptions(voices) {
        const voiceSelect = document.getElementById('tts-voice');
        if (!voiceSelect) {
            return;
        }

        const current = voiceSelect.value;
        voiceSelect.innerHTML = '';

        const autoOption = document.createElement('option');
        autoOption.value = '';
        autoOption.textContent = 'Auto select';
        voiceSelect.appendChild(autoOption);

        voices.forEach((voice) => {
            const option = document.createElement('option');
            option.value = voice.id;
            option.textContent = voice.name;
            voiceSelect.appendChild(option);
        });

        if ([...voiceSelect.options].some((option) => option.value === current)) {
            voiceSelect.value = current;
        }
    }

    async textToSpeech(text, messageId) {
        const settings = this.getSettings();
        if (!settings.enabled || !text?.trim()) {
            return;
        }

        const cacheKey = `${text}::${settings.language}::${settings.voice}::${settings.speed}`;
        if (this.audioCache.has(cacheKey)) {
            this.createAudioPlayer(this.audioCache.get(cacheKey), messageId);
            return;
        }

        try {
            const response = await fetch('/api/tts/generate', {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json'
                },
                credentials: 'include',
                body: JSON.stringify({
                    text,
                    language: settings.language,
                    voice: settings.voice || null,
                    speed: settings.speed
                })
            });

            const data = await response.json().catch(() => ({}));
            if (!response.ok) {
                throw new Error(window.appUi?.normalizeMessage?.(data.error || 'TTS generation failed.') || 'TTS generation failed.');
            }
            if (!data.audio_url) {
                throw new Error('The TTS service did not return an audio URL.');
            }

            this.audioCache.set(cacheKey, data.audio_url);
            this.createAudioPlayer(data.audio_url, messageId);
        } catch (error) {
            console.error('TTS generation failed:', error);
        }
    }

    getLanguageLabel(code, fallbackName) {
        const labels = {
            'zh-cn': 'Simplified Chinese',
            'en-us': 'English (US)',
            'en-uk': 'English (UK)',
            'ja-jp': 'Japanese',
            'ko-kr': 'Korean',
            'fr-fr': 'French',
            'de-de': 'German',
            'es-es': 'Spanish',
        };
        return labels[String(code).toLowerCase()] || fallbackName || code;
    }

    createAudioPlayer(audioUrl, messageId) {
        const messageElement = document.querySelector(`[data-message-id="${messageId}"]`);
        if (!messageElement) {
            return;
        }

        const existing = messageElement.querySelector('.audio-player');
        if (existing) {
            existing.remove();
        }

        const wrapper = document.createElement('div');
        wrapper.className = 'audio-player';

        const audio = document.createElement('audio');
        audio.controls = true;
        audio.preload = 'none';
        audio.src = audioUrl;

        const controls = document.createElement('div');
        controls.className = 'audio-controls';

        const playButton = document.createElement('button');
        playButton.type = 'button';
        playButton.textContent = '▶️';
        playButton.addEventListener('click', (event) => {
            event.stopPropagation();
            this.togglePlayback(audio);
        });

        const replayButton = document.createElement('button');
        replayButton.type = 'button';
        replayButton.textContent = '🔄';
        replayButton.addEventListener('click', (event) => {
            event.stopPropagation();
            audio.currentTime = 0;
            this.playAudio(audio);
        });

        audio.addEventListener('play', () => {
            this.currentAudio = audio;
            playButton.textContent = '⏸️';
        });
        audio.addEventListener('pause', () => {
            if (this.currentAudio === audio) {
                this.currentAudio = null;
            }
            playButton.textContent = '▶️';
        });
        audio.addEventListener('ended', () => {
            if (this.currentAudio === audio) {
                this.currentAudio = null;
            }
            playButton.textContent = '▶️';
        });

        controls.appendChild(playButton);
        controls.appendChild(replayButton);
        wrapper.appendChild(audio);
        wrapper.appendChild(controls);
        messageElement.appendChild(wrapper);

        this.audioElements.set(messageId, audio);
    }

    async playAudio(audio) {
        if (!this.hasUserInteracted) {
            return;
        }

        if (this.currentAudio && this.currentAudio !== audio) {
            this.currentAudio.pause();
            this.currentAudio.currentTime = 0;
        }

        try {
            await audio.play();
        } catch (error) {
            console.warn('Audio playback failed:', error);
        }
    }

    togglePlayback(audio) {
        if (audio.paused) {
            this.playAudio(audio);
        } else {
            audio.pause();
        }
    }
}

const ttsManager = new TTSManager();
window.ttsManager = ttsManager;

document.addEventListener('DOMContentLoaded', () => {
    ttsManager.init();
});
