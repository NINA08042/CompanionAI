# TTS 文本转语音功能使用说明

## 概述

本项目集成了基于kokoro-tts的文本转语音功能，可以将LLM生成的回答或其他文本转换为语音输出。

## 模型文件

TTS功能使用以下模型文件：
- `kokoro-v1.0.onnx` - 主模型文件
- `voices-v1.0.bin` - 声音文件

这些文件已放置在`tts`目录下。

## 使用方法

### 1. 通过聊天API使用TTS

在发送消息时，可以添加以下参数来启用TTS功能：

```json
{
    "message": "你好，请告诉我关于人工智能的知识",
    "generate_audio": true,
    "audio_lang": "zh-cn",      // 可选，默认zh-cn
    "audio_voice": "zh_female", // 可选，默认zh_female
    "audio_speed": 1.0          // 可选，默认1.0
}
```

API响应示例：

```json
{
    "message": {
        "id": "60d5f7e8a1b2c3d4e5f6a7b8",
        "conversation_id": "60d5f7e8a1b2c3d4e5f6a7b7",
        "user_id": "60d5f7e8a1b2c3d4e5f6a7b6",
        "role": "assistant",
        "content": "人工智能（Artificial Intelligence，简称AI）是计算机科学的一个分支...",
        "created_at": "2023-06-25T12:34:56Z"
    },
    "audio_available": true,
    "audio_url": "/api/chats/audio/tts_60d5f7e8a1b2c3d4e5f6a7b6_20230625_123456_789012.wav"
}
```

### 2. 直接使用TTS API

项目提供了专门的TTS API接口：

#### 文本转语音

- **URL**: `/api/tts`
- **方法**: `POST`
- **请求体**:
  ```json
  {
      "text": "要转换的文本内容",
      "lang": "zh-cn",      // 可选，默认zh-cn
      "voice": "zh_female", // 可选，默认zh_female
      "speed": 1.0,         // 可选，默认1.0
      "format": "wav"       // 可选，默认wav
  }
  ```
- **响应**: 直接返回音频文件

#### 获取支持的语言

- **URL**: `/api/tts/languages`
- **方法**: `GET`
- **响应**: 返回支持的语言列表

#### 获取可用的声音

- **URL**: `/api/tts/voices`
- **方法**: `GET`
- **响应**: 返回可用的声音列表

## 临时文件管理

系统会自动管理临时音频文件：
- 音频文件保存在`temp_audio`目录
- 系统会自动清理超过24小时的临时文件
- 清理服务每6小时运行一次

## 注意事项

1. 使用TTS功能需要先登录系统
2. 音频文件会占用磁盘空间，请确保服务器有足够的存储空间
3. 生成音频可能会增加API响应时间
4. 对于很长的文本，建议分段转换以避免处理时间过长

## 故障排除

### 常见问题

1. **TTS转换失败**
   - 检查kokoro-tts命令是否正确安装
   - 验证模型文件路径是否正确
   - 查看日志文件获取详细错误信息

2. **音频文件无法下载**
   - 检查临时音频目录权限
   - 确认文件是否已被清理（超过24小时的文件会被自动删除）

3. **API响应缓慢**
   - 对于长文本，考虑分段处理
   - 检查系统资源使用情况