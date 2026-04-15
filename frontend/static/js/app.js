const API_BASE_URL = `${window.location.protocol}//${window.location.host}/api`;

let currentUser = null;
let currentConversationId = null;
let currentConversationTitle = 'New conversation';
let isChatSubmitting = false;
let isInputComposing = false;

const avatarWidgetState = {
    ready: Boolean(window.live2DAvatarBridge),
    error: ''
};

window.appSession = {
    authenticated: false,
    user: null
};

function buildEmptyChatMarkup() {
    return `
        <div class="chat-empty-state">
            <span class="chat-empty-eyebrow">CompanionAI</span>
            <h2>Ready when you are</h2>
            <p>Start a new conversation, open the knowledge base, or bring CompanionAI Live2D into view.</p>
        </div>
    `;
}

function setSidebarOpen(isOpen) {
    document.body.classList.toggle('sidebar-open', Boolean(isOpen));
}

function closeSidebar() {
    setSidebarOpen(false);
}

function setTtsSettingsOpen(isOpen) {
    const panel = document.getElementById('tts-settings');
    if (!panel) return;
    panel.classList.toggle('open', Boolean(isOpen));
}

function closeTtsSettings() {
    setTtsSettingsOpen(false);
}

function toggleTtsSettings(forceValue) {
    const panel = document.getElementById('tts-settings');
    if (!panel) return;
    const nextValue = typeof forceValue === 'boolean'
        ? forceValue
        : !panel.classList.contains('open');
    if (nextValue) {
        window.live2DAvatarBridge?.closePanel?.();
        window.ragManager?.closePanel?.();
    }
    setTtsSettingsOpen(nextValue);
}

function escapeHtml(text) {
    return String(text)
        .replace(/&/g, '&amp;')
        .replace(/</g, '&lt;')
        .replace(/>/g, '&gt;')
        .replace(/"/g, '&quot;')
        .replace(/'/g, '&#39;');
}

const messageReplacements = [
    ['未认证，请先登录', 'You are not signed in yet. Please log in first.'],
    ['请求失败，请稍后重试', 'Request failed. Please try again shortly.'],
    ['网络请求失败', 'Network request failed.'],
    ['登录失败，请稍后重试', 'Sign-in failed. Please try again shortly.'],
    ['注册失败，请稍后重试', 'Registration failed. Please try again shortly.'],
    ['获取用户信息失败，请稍后重试', 'Failed to load your profile. Please try again shortly.'],
    ['登出失败，请稍后重试', 'Sign-out failed. Please try again shortly.'],
    ['用户名只能包含字母、数字和下划线', 'Username can only contain letters, numbers, and underscores.'],
    ['请输入有效的邮箱地址', 'Please enter a valid email address.'],
    ['密码必须包含至少一个数字', 'Password must include at least one number.'],
    ['密码必须包含至少一个字母', 'Password must include at least one letter.'],
    ['密码至少需要 6 位', 'Password must be at least 6 characters long.'],
    ['用户名至少需要 3 个字符', 'Username must be at least 3 characters long.'],
    ['邮箱已被注册', 'This email address is already in use.'],
    ['用户名已被使用', 'This username is already taken.'],
    ['邮箱或密码错误', 'Incorrect email or password.'],
    ['两次输入的密码不一致', 'Passwords do not match.'],
    ['实时语音链路已配置，但火山文本 LLM 未配置，请补充 VOLC_ARK_API_KEY', 'Realtime voice is configured, but the text LLM is missing. Add VOLC_ARK_API_KEY.'],
    ['火山文本 LLM 已配置，但缺少 VolcRTC 配置，当前仅保留文本聊天与知识库能力', 'The text LLM is configured, but VolcRTC is missing. Chat and retrieval remain available.'],
    ['缺少 VolcRTC 与火山文本 LLM 配置；实时语音和普通聊天回答都不可用，请先补全配置', 'VolcRTC and the text LLM are missing. Complete the configuration first.'],
    ['当前缺少 VolcRTC 配置', 'VolcRTC is not configured yet.'],
    ['无法获取当前聊天会话', 'Could not find the current chat session.'],
    ['实时会话发生错误', 'The realtime session reported an error.'],
    ['无法建立实时事件流', 'Could not open the realtime event stream.'],
    ['加载数字人配置失败', 'Failed to load the avatar configuration.'],
    ['实时事件流中断', 'The realtime event stream was interrupted.'],
    ['启动实时会话失败', 'Failed to start the realtime session.'],
    ['实时会话未连接', 'The realtime session is not connected.'],
    ['文本 LLM 配置缺失', 'The text LLM configuration is missing.'],
    ['火山文本 LLM 未配置', 'The Volcano text LLM is not configured.'],
    ['数字人面板初始化失败：未找到 Live2D 挂载节点。', 'Avatar panel failed to initialize: missing Live2D mount node.'],
    ['数字人面板初始化失败，请刷新页面后重试。', 'Avatar panel failed to initialize. Refresh the page and try again.'],
    ['对话生成失败', 'Response generation failed.'],
    ['流式输出失败', 'Streaming response failed.'],
    ['获取知识库文档失败，请稍后重试', 'Failed to load the knowledge base. Please try again shortly.'],
    ['上传失败，请稍后重试', 'Upload failed. Please try again shortly.'],
    ['删除失败，请稍后重试', 'Delete failed. Please try again shortly.'],
    ['知识库查询失败，请稍后重试', 'Knowledge query failed. Please try again shortly.'],
    ['获取知识库状态失败，请稍后重试', 'Failed to load the knowledge status. Please try again shortly.'],
];

function normalizeUiMessage(message, fallback = 'Something went wrong. Please try again.') {
    const raw = String(message || '').trim();
    if (!raw) {
        return fallback;
    }

    if (raw.includes('当前模型：') || raw.includes('Current model:')) {
        return 'CompanionAI Live2D is ready for realtime voice and text responses.';
    }

    let normalized = raw;
    for (const [source, target] of messageReplacements) {
        normalized = normalized.replaceAll(source, target);
    }

    return normalized;
}

function buildDefaultConversationTitle() {
    const timestamp = new Date().toLocaleString('en-US', {
        year: 'numeric',
        month: 'short',
        day: '2-digit',
        hour: '2-digit',
        minute: '2-digit',
    });
    return `Conversation - ${timestamp}`;
}

function displayConversationTitle(title) {
    const raw = String(title || '').trim();
    if (!raw) {
        return 'New conversation';
    }
    if (raw === '新对话') {
        return 'New conversation';
    }
    if (raw.startsWith('对话 - ')) {
        return raw.replace('对话 - ', 'Conversation - ');
    }
    return raw;
}

function renderMarkdown(content) {
    const rawContent = content || '';
    if (window.marked && window.DOMPurify) {
        const html = window.marked.parse(rawContent, { breaks: true, gfm: true });
        return window.DOMPurify.sanitize(html);
    }
    return escapeHtml(rawContent).replace(/\n/g, '<br>');
}

function renderPlainText(content) {
    return escapeHtml(content || '').replace(/\n/g, '<br>');
}

function ensureNotificationContainer() {
    let container = document.querySelector('.notification-container');
    if (!container) {
        container = document.createElement('div');
        container.className = 'notification-container';
        document.body.appendChild(container);
    }
    return container;
}

function showToast(message, type = 'info', duration = 2600) {
    if (!message) return;
    const container = ensureNotificationContainer();
    const toast = document.createElement('div');
    toast.className = `notification-toast ${type}`;
    toast.textContent = normalizeUiMessage(message);
    container.appendChild(toast);

    window.setTimeout(() => {
        toast.remove();
    }, duration);
}

function showConfirmDialog({ title, message, confirmText = 'Confirm', cancelText = 'Cancel', danger = false }) {
    return new Promise((resolve) => {
        const overlay = document.createElement('div');
        overlay.className = 'confirm-overlay';
        overlay.innerHTML = `
            <div class="confirm-dialog" role="dialog" aria-modal="true">
                <h3>${escapeHtml(title || 'Please confirm')}</h3>
                <p>${escapeHtml(normalizeUiMessage(message, ''))}</p>
                <div class="confirm-actions">
                    <button type="button" class="btn btn-secondary" data-confirm-cancel>${escapeHtml(cancelText)}</button>
                    <button type="button" class="btn ${danger ? 'btn-primary' : 'btn-primary'}" data-confirm-ok>${escapeHtml(confirmText)}</button>
                </div>
            </div>
        `;

        const close = (result) => {
            overlay.remove();
            resolve(result);
        };

        overlay.addEventListener('click', (event) => {
            if (event.target === overlay) {
                close(false);
            }
        });
        overlay.querySelector('[data-confirm-cancel]').addEventListener('click', () => close(false));
        overlay.querySelector('[data-confirm-ok]').addEventListener('click', () => close(true));

        document.body.appendChild(overlay);
    });
}

function showInlineChatError(message) {
    const chatContainer = document.getElementById('chat-container');
    if (!chatContainer || !message) return;

    const errorElement = document.createElement('div');
    errorElement.className = 'error-message';
    errorElement.style.display = 'block';
    errorElement.textContent = normalizeUiMessage(message);
    chatContainer.appendChild(errorElement);
    chatContainer.scrollTop = chatContainer.scrollHeight;

    window.setTimeout(() => errorElement.remove(), 5000);
}

function setCurrentUser(user) {
    currentUser = user || null;
    window.appSession.authenticated = Boolean(user);
    window.appSession.user = user || null;
}

function clearSessionState() {
    currentUser = null;
    currentConversationId = null;
    currentConversationTitle = 'New conversation';
    window.appSession.authenticated = false;
    window.appSession.user = null;
}

async function apiRequest(endpoint, method = 'GET', data = null, options = {}) {
    const response = await fetch(`${API_BASE_URL}${endpoint}`, {
        method,
        credentials: 'include',
        headers: {
            'Content-Type': 'application/json',
            ...(options.headers || {})
        },
        body: data && method !== 'GET' ? JSON.stringify(data) : undefined
    }).catch((error) => {
        throw new Error(normalizeUiMessage(error.message || 'Network request failed.'));
    });

    if (response.status === 401) {
        clearSessionState();
        if (options.redirectOnUnauthorized) {
            window.location.href = options.redirectOnUnauthorized;
        }
        const errorData = await response.json().catch(() => ({}));
        throw new Error(normalizeUiMessage(errorData.error || 'You are not signed in yet. Please log in first.'));
    }

    const dataBody = await response.json().catch(() => ({}));
    if (!response.ok) {
        throw new Error(normalizeUiMessage(dataBody.error || 'Request failed. Please try again shortly.'));
    }

    return dataBody;
}

async function fetchCurrentUser({ redirectOnUnauthorized = null } = {}) {
    const profile = await apiRequest('/users/profile', 'GET', null, {
        redirectOnUnauthorized
    });
    setCurrentUser(profile);
    return profile;
}

async function register(username, email, password) {
    return apiRequest('/users/register', 'POST', { username, email, password });
}

async function login(email, password) {
    return apiRequest('/users/login', 'POST', { email, password });
}

async function logout() {
    try {
        await apiRequest('/users/logout', 'POST');
    } catch (error) {
        console.warn('Sign-out request failed, clearing local session state anyway:', error);
    } finally {
        clearSessionState();
        window.location.href = '/';
    }
}

async function getConversations() {
    return apiRequest('/chats/conversations', 'GET', null, {
        redirectOnUnauthorized: '/login'
    });
}

async function createConversation(title = null) {
    return apiRequest('/chats/conversations', 'POST', { title: title || buildDefaultConversationTitle() }, {
        redirectOnUnauthorized: '/login'
    });
}

async function getConversationDetail(conversationId) {
    return apiRequest(`/chats/conversations/${conversationId}`, 'GET', null, {
        redirectOnUnauthorized: '/login'
    });
}

async function updateConversationTitle(conversationId, title) {
    return apiRequest(`/chats/conversations/${conversationId}`, 'PUT', { title }, {
        redirectOnUnauthorized: '/login'
    });
}

async function deleteConversation(conversationId) {
    return apiRequest(`/chats/conversations/${conversationId}`, 'DELETE', null, {
        redirectOnUnauthorized: '/login'
    });
}

async function streamChatResponse(conversationId, message, callbacks = {}) {
    const { onDelta, onDone, onError, useRag = true } = callbacks;
    const response = await fetch(`${API_BASE_URL}/chats/chat/stream`, {
        method: 'POST',
        credentials: 'include',
        headers: {
            'Content-Type': 'application/json'
        },
        body: JSON.stringify({
            conversation_id: conversationId,
            message,
            use_rag: useRag
        })
    });

    if (response.status === 401) {
        clearSessionState();
        window.location.href = '/login';
        return;
    }

    if (!response.ok || !response.body) {
        const errorData = await response.clone().json().catch(() => ({}));
        throw new Error(normalizeUiMessage(errorData.error || 'Streaming response failed.'));
    }

    const reader = response.body.getReader();
    const decoder = new TextDecoder('utf-8');
    let buffer = '';

    const handlePayload = async (payload) => {
        if (!payload) return;
        if (payload.event === 'delta' && payload.content && onDelta) {
            onDelta(payload.content);
        }
        if (payload.event === 'done' && onDone) {
            await onDone(payload);
        }
        if (payload.event === 'error') {
            if (onError) onError(payload);
            throw new Error(normalizeUiMessage(payload.message || 'Streaming response failed.'));
        }
    };

    const parseSseChunk = async (chunk) => {
        const lines = chunk.split('\n');
        const dataLines = lines.filter((line) => line.startsWith('data:'));
        if (dataLines.length === 0) return;
        const dataString = dataLines.map((line) => line.slice(5).trimStart()).join('\n');
        if (!dataString) return;
        try {
            await handlePayload(JSON.parse(dataString));
        } catch (error) {
            console.warn('Failed to parse streaming payload:', error);
        }
    };

    while (true) {
        const { value, done } = await reader.read();
        if (done) break;
        buffer += decoder.decode(value, { stream: true });
        const chunks = buffer.split('\n\n');
        buffer = chunks.pop() || '';
        for (const chunk of chunks) {
            await parseSseChunk(chunk);
        }
    }

    if (buffer.trim()) {
        await parseSseChunk(buffer);
    }
}

function syncTextareaHeight(textarea) {
    if (!textarea) return;
    textarea.style.height = 'auto';
    textarea.style.height = `${Math.min(textarea.scrollHeight, 200)}px`;
}

function updateUserInfoDisplay() {
    const userInfo = document.getElementById('user-info');
    if (!userInfo || !currentUser) return;
    userInfo.innerHTML = `
        <div class="user-avatar">${escapeHtml((currentUser.username || 'U').charAt(0).toUpperCase())}</div>
        <span>${escapeHtml(currentUser.username)}</span>
    `;
}

async function renderConversationList() {
    const conversationList = document.getElementById('conversation-list');
    if (!conversationList) return;

    conversationList.innerHTML = '<div class="loading"><div class="loading-spinner"></div> Loading conversations...</div>';

    try {
        const conversations = await getConversations();
        conversationList.innerHTML = '';

        if (conversations.length === 0) {
            conversationList.innerHTML = '<div class="conversation-list-empty">No chats yet. Start a new conversation to begin.</div>';
            return;
        }

        conversations.forEach((conversation) => {
            const item = document.createElement('div');
            item.className = `conversation-item ${conversation.id === currentConversationId ? 'active' : ''}`;
            item.dataset.id = conversation.id;
            item.innerHTML = `
                <div class="conversation-title">${escapeHtml(displayConversationTitle(conversation.title))}</div>
                <div class="conversation-preview">${conversation.message_count} messages</div>
            `;
            item.addEventListener('click', () => {
                void selectConversation(conversation.id, displayConversationTitle(conversation.title));
                closeSidebar();
            });
            conversationList.appendChild(item);
        });
    } catch (error) {
        conversationList.innerHTML = `<div class="error-message" style="display:block;">Failed to load conversations: ${escapeHtml(normalizeUiMessage(error.message))}</div>`;
    }
}

function createMessageElement(message) {
    const element = document.createElement('div');
    element.className = `chat-message ${message.role}`;
    element.dataset.messageId = message.id || '';

    const avatarText = message.role === 'user'
        ? escapeHtml((currentUser?.username || 'U').charAt(0).toUpperCase())
        : 'A';
    const bubbleClass = message.role === 'assistant' ? 'message-bubble markdown-body' : 'message-bubble';
    const bubbleContent = message.content
        ? (message.role === 'assistant' ? renderMarkdown(message.content) : renderPlainText(message.content))
        : (message.role === 'assistant'
            ? '<div class="loading"><div class="loading-spinner"></div> Thinking...</div>'
            : '');

    element.innerHTML = `
        <div class="avatar">${avatarText}</div>
        <div class="message-content">
            <div class="${bubbleClass}">${bubbleContent}</div>
        </div>
    `;

    return element;
}

function updateMessageElement(messageId, content) {
    const messageElement = document.querySelector(`[data-message-id="${messageId}"]`);
    if (!messageElement) return;

    const bubble = messageElement.querySelector('.message-bubble');
    if (!bubble) return;

    if (messageElement.classList.contains('assistant')) {
        bubble.classList.add('markdown-body');
        bubble.innerHTML = renderMarkdown(content);
    } else {
        bubble.innerHTML = renderPlainText(content);
    }
}

async function renderConversationMessages(conversationId) {
    const chatContainer = document.getElementById('chat-container');
    if (!chatContainer) return;

    chatContainer.innerHTML = '<div class="loading"><div class="loading-spinner"></div> Loading messages...</div>';

    try {
        const conversation = await getConversationDetail(conversationId);
        chatContainer.innerHTML = '';

        if (!Array.isArray(conversation.messages) || conversation.messages.length === 0) {
            chatContainer.innerHTML = buildEmptyChatMarkup();
            return;
        }

        conversation.messages.forEach((message) => {
            const messageElement = createMessageElement(message);
            chatContainer.appendChild(messageElement);

            if (message.role === 'assistant' && message.content && window.ttsManager) {
                window.setTimeout(() => {
                    window.ttsManager.textToSpeech(message.content, message.id);
                }, 300);
            }
        });

        chatContainer.scrollTop = chatContainer.scrollHeight;
    } catch (error) {
        chatContainer.innerHTML = `<div class="error-message" style="display:block;">Failed to load messages: ${escapeHtml(normalizeUiMessage(error.message))}</div>`;
    }
}

async function selectConversation(conversationId, title) {
    currentConversationId = conversationId;
    currentConversationTitle = displayConversationTitle(title || 'New conversation');

    const navbarTitle = document.getElementById('navbar-title');
    if (navbarTitle) {
        navbarTitle.textContent = currentConversationTitle;
    }

    document.querySelectorAll('.conversation-item').forEach((item) => {
        item.classList.toggle('active', item.dataset.id === conversationId);
    });

    await renderConversationMessages(conversationId);

    window.dispatchEvent(new CustomEvent('chat-conversation-changed', {
        detail: {
            conversationId,
            title: currentConversationTitle
        }
    }));
}

async function ensureConversation() {
    if (currentConversationId) {
        return currentConversationId;
    }

    const conversation = await createConversation();
    currentConversationId = conversation.id;
    currentConversationTitle = displayConversationTitle(conversation.title);
    await renderConversationList();
    await renderConversationMessages(currentConversationId);

    const navbarTitle = document.getElementById('navbar-title');
    if (navbarTitle) {
        navbarTitle.textContent = currentConversationTitle;
    }

    window.dispatchEvent(new CustomEvent('chat-conversation-changed', {
        detail: {
            conversationId: currentConversationId,
            title: currentConversationTitle
        }
    }));

    return currentConversationId;
}

async function refreshCurrentConversationHistory() {
    if (!currentConversationId) return;
    await renderConversationMessages(currentConversationId);
}

function setSendingState(isSending) {
    isChatSubmitting = isSending;
    const chatInput = document.getElementById('chat-input');
    const sendBtn = document.getElementById('send-btn');
    const toolBtn = document.getElementById('tool-toggle-btn');

    if (chatInput) chatInput.disabled = isSending;
    if (sendBtn) sendBtn.disabled = isSending;
    if (toolBtn) toolBtn.disabled = isSending;
}

async function handleSendMessage(event) {
    event.preventDefault();
    if (isChatSubmitting) return;

    const chatInput = document.getElementById('chat-input');
    const chatContainer = document.getElementById('chat-container');
    if (!chatInput || !chatContainer) return;

    const rawMessage = chatInput.value;
    const message = rawMessage.trim();
    if (!message) return;

    setSendingState(true);
    chatInput.value = '';
    syncTextareaHeight(chatInput);

    try {
        const conversationId = await ensureConversation();

        if (window.live2DAvatarBridge?.isConnected?.()) {
            await window.live2DAvatarBridge.sendText(message);
            await renderConversationList();
            await refreshCurrentConversationHistory();
            chatContainer.scrollTop = chatContainer.scrollHeight;
            return;
        }

        const userMessageElement = createMessageElement({ role: 'user', content: message });
        chatContainer.appendChild(userMessageElement);

        const assistantMessageId = `assistant-${Date.now()}`;
        const assistantMessageElement = createMessageElement({
            id: assistantMessageId,
            role: 'assistant',
            content: ''
        });
        chatContainer.appendChild(assistantMessageElement);
        chatContainer.scrollTop = chatContainer.scrollHeight;

        let streamedContent = '';
        let finalMessageId = assistantMessageId;

        try {
            await streamChatResponse(conversationId, message, {
                useRag: true,
                onDelta: (delta) => {
                    streamedContent += delta;
                    updateMessageElement(assistantMessageId, streamedContent);
                    chatContainer.scrollTop = chatContainer.scrollHeight;
                },
                onDone: async (payload) => {
                    const finalMessage = payload.message || {};
                    const finalContent = finalMessage.content || streamedContent;
                    if (finalMessage.id) {
                        finalMessageId = finalMessage.id;
                        assistantMessageElement.dataset.messageId = finalMessageId;
                    }
                    updateMessageElement(assistantMessageId, finalContent);
                    await renderConversationList();
                    if (finalContent && window.ttsManager) {
                        window.setTimeout(() => {
                            window.ttsManager.textToSpeech(finalContent, finalMessageId);
                        }, 320);
                    }
                },
                onError: (payload) => {
                    throw new Error(normalizeUiMessage(payload?.message || 'Response generation failed.'));
                }
            });
        } catch (streamError) {
            assistantMessageElement.remove();
            await renderConversationList();
            await refreshCurrentConversationHistory();
            throw streamError;
        }

        chatContainer.scrollTop = chatContainer.scrollHeight;
    } catch (error) {
        showInlineChatError(`Failed to send message: ${normalizeUiMessage(error.message)}`);
        showToast(error.message, 'error', 3200);
    } finally {
        setSendingState(false);
        chatInput.focus();
    }
}

function initToolMenu() {
    const toolToggleBtn = document.getElementById('tool-toggle-btn');
    const toolMenu = document.getElementById('tool-menu');
    if (!toolToggleBtn || !toolMenu) return;

    const closeMenu = () => toolMenu.classList.remove('open');

    toolToggleBtn.addEventListener('click', (event) => {
        event.stopPropagation();
        toolMenu.classList.toggle('open');
    });

    toolMenu.addEventListener('click', (event) => {
        event.stopPropagation();
    });

    toolMenu.querySelectorAll('.tool-menu-item').forEach((item) => {
        item.addEventListener('click', closeMenu);
    });

    document.addEventListener('click', (event) => {
        if (!toolMenu.contains(event.target) && !event.target.closest('#tool-toggle-btn')) {
            closeMenu();
        }
    });

    document.addEventListener('keydown', (event) => {
        if (event.key === 'Escape') {
            closeMenu();
        }
    });
}

function bindSidebarControls() {
    const sidebarToggleBtn = document.getElementById('sidebar-toggle-btn');
    const sidebarCloseBtn = document.getElementById('sidebar-close-btn');
    const sidebarOverlay = document.getElementById('sidebar-overlay');

    sidebarToggleBtn?.addEventListener('click', () => setSidebarOpen(true));
    sidebarCloseBtn?.addEventListener('click', closeSidebar);
    sidebarOverlay?.addEventListener('click', closeSidebar);
}

function bindTtsSettingsPanel() {
    const ttsToggleBtn = document.getElementById('tts-toggle-btn');
    const ttsPanel = document.getElementById('tts-settings');
    const ttsCloseBtn = document.getElementById('tts-settings-close');

    if (!ttsToggleBtn || !ttsPanel || !ttsCloseBtn) {
        return;
    }

    ttsToggleBtn.addEventListener('click', () => {
        toggleTtsSettings();
    });

    ttsCloseBtn.addEventListener('click', () => {
        closeTtsSettings();
    });

    document.addEventListener('click', (event) => {
        if (!ttsPanel.classList.contains('open')) {
            return;
        }
        if (ttsPanel.contains(event.target) || event.target.closest('#tts-toggle-btn')) {
            return;
        }
        closeTtsSettings();
    });

    document.addEventListener('keydown', (event) => {
        if (event.key === 'Escape') {
            closeTtsSettings();
        }
    });
}

function bindComposerEvents() {
    const chatForm = document.getElementById('chat-form');
    const chatInput = document.getElementById('chat-input');
    const sendBtn = document.getElementById('send-btn');

    if (!chatForm || !chatInput || !sendBtn) return;

    chatForm.addEventListener('submit', (event) => {
        void handleSendMessage(event);
    });

    chatInput.addEventListener('input', () => {
        syncTextareaHeight(chatInput);
    });

    chatInput.addEventListener('compositionstart', () => {
        isInputComposing = true;
    });

    chatInput.addEventListener('compositionend', () => {
        isInputComposing = false;
    });

    chatInput.addEventListener('keydown', (event) => {
        if (event.key !== 'Enter' || event.shiftKey) {
            return;
        }

        if (event.isComposing || isInputComposing) {
            return;
        }

        event.preventDefault();
        if (!isChatSubmitting) {
            chatForm.requestSubmit();
        }
    });

    syncTextareaHeight(chatInput);
}

async function initChatApp() {
    try {
        await fetchCurrentUser({ redirectOnUnauthorized: '/login' });
    } catch (error) {
        console.warn('Chat page authentication failed:', error.message);
        return;
    }

    updateUserInfoDisplay();

    window.dispatchEvent(new CustomEvent('chat-auth-ready', {
        detail: { user: currentUser }
    }));

    await renderConversationList();
    const conversations = await getConversations().catch(() => []);
    if (conversations.length > 0) {
        await selectConversation(conversations[0].id, conversations[0].title);
    } else {
        const navbarTitle = document.getElementById('navbar-title');
        if (navbarTitle) navbarTitle.textContent = 'New conversation';
        const chatContainer = document.getElementById('chat-container');
        if (chatContainer) {
            chatContainer.innerHTML = buildEmptyChatMarkup();
        }
    }
}

function initLoginPage() {
    const loginForm = document.getElementById('login-form');
    if (!loginForm) return;

    loginForm.addEventListener('submit', async (event) => {
        event.preventDefault();

        const email = document.getElementById('email').value.trim();
        const password = document.getElementById('password').value;
        const errorElement = document.getElementById('error-message');
        const submitButton = loginForm.querySelector('button[type="submit"]');

        errorElement.style.display = 'none';
        errorElement.textContent = '';
        submitButton.disabled = true;

        try {
            await login(email, password);
            await fetchCurrentUser();
            window.location.href = '/chat';
        } catch (error) {
            errorElement.textContent = normalizeUiMessage(error.message, 'Sign-in failed. Please try again shortly.');
            errorElement.style.display = 'block';
        } finally {
            submitButton.disabled = false;
        }
    });
}

function initRegisterPage() {
    const registerForm = document.getElementById('register-form');
    if (!registerForm) return;

    registerForm.addEventListener('submit', async (event) => {
        event.preventDefault();

        const username = document.getElementById('username').value.trim();
        const email = document.getElementById('email').value.trim();
        const password = document.getElementById('password').value;
        const confirmPassword = document.getElementById('confirm-password').value;
        const errorElement = document.getElementById('error-message');
        const successElement = document.getElementById('success-message');
        const submitButton = registerForm.querySelector('button[type="submit"]');

        errorElement.style.display = 'none';
        errorElement.textContent = '';
        successElement.style.display = 'none';
        successElement.textContent = '';

        if (password !== confirmPassword) {
            errorElement.textContent = 'Passwords do not match.';
            errorElement.style.display = 'block';
            return;
        }

        submitButton.disabled = true;

        try {
            await register(username, email, password);
            successElement.textContent = 'Account created. Redirecting to sign in...';
            successElement.style.display = 'block';
            registerForm.reset();
            window.setTimeout(() => {
                window.location.href = '/login';
            }, 1200);
        } catch (error) {
            errorElement.textContent = normalizeUiMessage(error.message, 'Registration failed. Please try again shortly.');
            errorElement.style.display = 'block';
        } finally {
            submitButton.disabled = false;
        }
    });
}

function initLandingPage() {
    const pathname = window.location.pathname;
    if (pathname !== '/' && pathname !== '/index.html') return;

    fetchCurrentUser().then(() => {
        window.location.href = '/chat';
    }).catch(() => {
        // Anonymous visitors stay on the landing page.
    });
}

function bindChatActions() {
    const newChatBtn = document.getElementById('new-chat-btn');
    const logoutBtn = document.getElementById('logout-btn');
    const refreshBtn = document.getElementById('refresh-chat-btn');
    const avatarToggleBtn = document.getElementById('avatar-toggle-btn');

    if (newChatBtn) {
        newChatBtn.addEventListener('click', async () => {
            try {
                const conversation = await createConversation();
                await selectConversation(conversation.id, conversation.title);
                await renderConversationList();
                closeSidebar();
            } catch (error) {
                showToast(error.message, 'error');
            }
        });
    }

    if (logoutBtn) {
        logoutBtn.addEventListener('click', () => {
            void logout();
        });
    }

    if (refreshBtn) {
        refreshBtn.addEventListener('click', () => {
            void refreshCurrentConversationHistory();
        });
    }

    if (avatarToggleBtn) {
        avatarToggleBtn.addEventListener('click', () => {
            window.ragManager?.closePanel?.();
            closeTtsSettings();
            if (window.live2DAvatarBridge?.togglePanel) {
                avatarWidgetState.ready = true;
                avatarWidgetState.error = '';
                window.live2DAvatarBridge.togglePanel();
                return;
            }

            window.dispatchEvent(new CustomEvent('avatar-panel-toggle'));
            window.setTimeout(() => {
                if (window.live2DAvatarBridge?.togglePanel) {
                    avatarWidgetState.ready = true;
                    avatarWidgetState.error = '';
                    return;
                }

                avatarWidgetState.ready = false;
                const message = normalizeUiMessage(avatarWidgetState.error || 'Avatar panel failed to initialize. Refresh the page and try again.');
                showInlineChatError(message);
            }, 120);
        });
    }
}

function registerGlobalEvents() {
    window.addEventListener('live2d-avatar-ready', () => {
        avatarWidgetState.ready = true;
        avatarWidgetState.error = '';
    });

    window.addEventListener('live2d-avatar-error', (event) => {
        avatarWidgetState.ready = false;
        avatarWidgetState.error = normalizeUiMessage(event?.detail?.message || 'Avatar panel failed to initialize. Refresh the page and try again.');
        console.error('Live2D widget bootstrap failed:', avatarWidgetState.error);
    });

    window.addEventListener('live2d-avatar-history-updated', async (event) => {
        const conversationId = event?.detail?.conversationId;
        await renderConversationList();
        if (!conversationId || conversationId === currentConversationId) {
            await refreshCurrentConversationHistory();
        }
    });
}

window.chatAppBridge = {
    ensureConversation,
    getCurrentConversationId: () => currentConversationId,
    getCurrentConversationTitle: () => currentConversationTitle,
    refreshConversationHistory: refreshCurrentConversationHistory,
    renderConversationList
};

window.appUi = {
    showToast,
    showConfirmDialog,
    normalizeMessage: normalizeUiMessage,
    closeTtsSettings
};

window.toggleTtsSettings = toggleTtsSettings;

document.addEventListener('DOMContentLoaded', async () => {
    registerGlobalEvents();

    const pathname = window.location.pathname;

    if (pathname === '/' || pathname === '/index.html') {
        initLandingPage();
        return;
    }

    if (pathname === '/login' || pathname === '/login.html') {
        initLoginPage();
        return;
    }

    if (pathname === '/register' || pathname === '/register.html') {
        initRegisterPage();
        return;
    }

    if (pathname === '/chat' || pathname === '/chat.html') {
        bindComposerEvents();
        bindChatActions();
        bindSidebarControls();
        bindTtsSettingsPanel();
        initToolMenu();
        await initChatApp();
    }
});
