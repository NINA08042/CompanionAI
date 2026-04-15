# TTS API 使用说明

## 前端与后端交互接口

本文档详细说明了前端与后端TTS服务的交互接口，确保前端能够正确调用后端API获取语音合成功能。

## 1. API 基础路径

所有TTS相关API都以 `/api/tts/` 为基础路径。

## 2. 获取支持的语言列表

### 接口：`GET /api/tts/languages`

**请求参数**：无

**响应格式**：
```json
[
  {
    "code": "zh-cn",
    "name": "中文(简体)"
  },
  {
    "code": "en-us",
    "name": "英语(美国)"
  }
  // 其他支持的语言...
]
```

**前端调用示例**：
```javascript
async function fetchLanguages() {
  try {
    const response = await fetch('/api/tts/languages');
    if (response.ok) {
      return await response.json();
    }
  } catch (error) {
    console.error('获取语言列表失败:', error);
  }
}
```

## 3. 获取支持的声音列表

### 接口：`GET /api/tts/voices?language={language_code}`

**请求参数**：
- `language`：语言代码，如 `zh-cn`、`en-us` 等

**响应格式**：
```json
[
  {
    "id": "af_sarah",
    "name": "Sarah"
  },
  {
    "id": "am_adam",
    "name": "Adam"
  }
  // 其他支持的声音...
]
```

**前端调用示例**：
```javascript
async function fetchVoices(language) {
  try {
    const response = await fetch(`/api/tts/voices?language=${language}`);
    if (response.ok) {
      return await response.json();
    }
  } catch (error) {
    console.error('获取声音列表失败:', error);
  }
}
```

## 4. 生成语音合成音频

### 接口：`POST /api/tts/generate`

**请求参数**：JSON 格式的请求体
```json
{
  "text": "你好，这是一段测试文本。",
  "language": "zh-cn",
  "voice": "default",
  "speed": 1.0
}
```

**参数说明**：
- `text`：需要合成的文本内容
- `language`：语言代码
- `voice`：声音ID，使用 `default` 表示使用默认声音
- `speed`：语速，范围 0.5 - 2.0，默认为 1.0

**响应格式**：
```json
{
  "audio_url": "/temp/audio/20240806_123456_abc123.wav",
  "audio_duration": 5.2, // 可选：音频时长（秒）
  "text_length": 10     // 可选：文本长度
}
```

**前端调用示例**：
```javascript
async function generateTTS(text, language, voice, speed) {
  try {
    const response = await fetch('/api/tts/generate', {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json'
      },
      body: JSON.stringify({
        text,
        language,
        voice,
        speed
      })
    });
    
    if (response.ok) {
      return await response.json();
    } else {
      const errorText = await response.text();
      console.error('TTS生成失败:', errorText);
      throw new Error(`TTS生成失败: ${errorText}`);
    }
  } catch (error) {
    console.error('TTS请求错误:', error);
    throw error;
  }
}
```

## 5. 音频播放

获取到 `audio_url` 后，可以使用 HTML5 的 `Audio` 元素播放音频：

```javascript
function playAudio(audioUrl) {
  const audio = new Audio(audioUrl);
  audio.play().catch(error => {
    console.error('音频播放失败:', error);
  });
  return audio;
}
```

## 6. 错误处理

前端应该妥善处理以下可能的错误情况：

1. **网络错误**：API 调用失败
2. **服务器错误**：5xx 状态码
3. **参数错误**：4xx 状态码，通常会返回详细的错误信息
4. **音频URL无效**：无法加载或播放生成的音频文件

## 7. 性能优化建议

1. **缓存策略**：对相同文本和参数的TTS请求进行缓存，避免重复生成
2. **延迟加载**：仅在需要时加载TTS功能相关资源
3. **分批处理**：对于长文本，考虑分批次生成和播放
4. **预加载**：可以提前加载常用语言的声音列表

## 8. 安全注意事项

1. **防止滥用**：不要在前端暴露API密钥
2. **请求限制**：尊重后端的请求频率限制
3. **内容过滤**：避免发送不适当的文本进行语音合成

---

## 9. 前端实现的最佳实践

1. **用户控制**：提供开关让用户决定是否启用TTS功能
2. **设置选项**：允许用户自定义语言、声音和语速
3. **反馈机制**：显示TTS生成状态和进度
4. **资源管理**：合理管理音频资源，避免内存泄漏
5. **兼容性**：确保在不同浏览器中都能正常工作