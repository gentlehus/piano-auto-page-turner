# Phase 1: YouTube → MIDI Pipeline

## 目标

将 YouTube 钢琴视频转换为高质量 MIDI 文件。

**完成标准:**
- [ ] 支持任意 YouTube URL 输入
- [ ] 输出标准 MIDI 文件 (format 0)
- [ ] 音符准确率 > 90% (在测试集上)
- [ ] 转录时间 < 2x 视频时长

## 任务分解

### Task 1.1: 依赖安装与模型下载

**描述:** 安装 `piano_transcription_inference` 并下载预训练模型。

**子任务:**
- [ ] 将 `piano_transcription_inference` 加入 pyproject.toml
- [ ] 添加模型下载脚本 (自动下载到 `models/`)
- [ ] 验证模型加载 (单元测试)

**依赖:**
- 需要 CUDA 或 CPU
- 模型大小 ~200MB

**验收:**
```bash
python -c "from piano_transcription import PianoTranscription; print('OK')"
```

---

### Task 1.2: yt-dlp 下载器实现

**描述:** 实现可靠、可恢复的 YouTube 下载器。

**子任务:**
- [ ] 实现 `_download_video()` 异步下载
- [ ] 支持断点续传 (resume)
- [ ] 提取 metadata (标题、时长、作者)
- [ ] 错误处理 (网络超时、地理限制、私享视频)
- [ ] 下载进度回调 (WebSocket 推送)

**依赖:**
- yt-dlp
- asyncio

**验收:**
```python
pipeline = YouTubePipeline()
result = await pipeline.transcribe("https://youtu.be/valid_id")
assert os.path.exists(result["midi_path"])
```

---

### Task 1.3: FFmpeg 音频提取优化

**描述:** 使用 FFmpeg 高效提取 WAV 音频。

**子任务:**
- [ ] 统一采样率 (16kHz) 和声道 (mono)
- [ ] 响度标准化 (loudnorm filter)
- [ ] 支持格式转换 (mp4 → wav, webm → wav)
- [ ] 验证音频时长与视频匹配

**优化目标:**
- 处理速度 > 2x 实时
- 内存占用 < 500MB

---

### Task 1.4: 转录质量提升

**描述:** 优化 `piano_transcription_inference` 输出质量。

**子任务:**
- [ ] 调整 onset/offset 阈值
- [ ] 实现 note merge (连接断开的音符)
- [ ] 实现 pedal detection (踏板处理)
- [ ] 过滤 spurious notes (基于时长阈值)
- [ ] 多音部处理 (chord 识别)

**测试数据:**
- 准备 5 首不同难度的钢琴视频测试集

---

### Task 1.5: 异步 API 改进

**描述:** 将 YouTube 转录改为后台任务，避免阻塞。

**子任务:**
- [ ] 实现任务队列 (Redis 或 asyncio.Queue)
- [ ] `/api/youtube/transcribe` 立即返回 task_id
- [ ] `/api/tasks/{task_id}` 查询状态
- [ ] WebSocket 推送任务进度 (downloading → extracting → transcribing → done)
- [ ] 任务超时清理 (24小时)

**状态枚举:**
```python
class TaskStatus:
    PENDING = "pending"
    PROCESSING = "processing"
    DOWNLOADING = "downloading"
    EXTRACTING = "extracting"
    TRANSCRIBING = "transcribing"
    COMPLETED = "completed"
    FAILED = "failed"
```

---

### Task 1.6: 性能基准测试

**描述:** 建立性能基准，确保满足 SLA。

**子任务:**
- [ ] 脚本 `scripts/benchmark_transcribe.py`
- [ ] 测试不同视频时长 (1min, 5min, 10min, 30min)
- [ ] 记录各阶段耗时 (下载、提取、转录)
- [ ] 内存和 CPU 峰值记录
- [ ] 自动生成性能报告

**验收标准:**
- 平均转录时间 < 2x 视频时长
- 峰值内存 < 4GB
- 成功率 > 95%

---

## 技术参考

### piano_transcription_inference 参数

```python
PianoTranscription(
    model_type=" onsets_frames",  # or "basic"
    model_size="medium",           # tiny/small/medium/large
    onset_threshold=0.5,
    offset_threshold=0.5,
    frame_threshold=0.5,
    device="cuda" if torch.cuda.is_available() else "cpu",
)
```

### yt-dlp 最佳实践

```python
ydl_opts = {
    'format': 'bestaudio/best',
    'outtmpl': '%(id)s.%(ext)s',
    'quiet': True,
    'no_warnings': True,
    'extractaudio': True,
    'audioformat': 'wav',
    'audioquality': '0',
}
```

---

## 风险与缓解

| 风险 | 影响 | 缓解措施 |
|-----|------|---------|
| 钢琴转录准确率不佳 | 高 | 集成多个模型, 提供后处理 |
| YouTube 下载受限 | 中 | 提供本地音频上传作为备用 |
| 模型下载超时 | 中 | 提供清华大学镜像源 |
| 音频质量差 | 中 | 实现音频增强预处理 |
| GPU 内存不足 | 高 | 支持 CPU 降级, 分段处理 |

---

## 交付物

- [x] `backend/services/youtube_pipeline.py`
- [ ] `backend/api/routes.py` 更新 (异步任务)
- [ ] `backend/models/task.py` (任务模型)
- [ ] `scripts/benchmark_transcribe.py`
- [ ] 单元测试: `tests/test_youtube_pipeline.py`
- [ ] 文档更新: `docs/phase1-completion.md`

---

**准备开始 Phase 1 任务分解细化**