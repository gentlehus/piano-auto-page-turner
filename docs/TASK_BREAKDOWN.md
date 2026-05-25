# 钢琴自动翻页系统 — 开发任务分解

版本：v0.2
日期：2026-05-24
状态基准：项目已初始化，部分模块已有骨架代码

---

## 阶段总览

| 阶段 | 名称 | 工期 | 状态 |
|------|------|------|------|
| Phase 0 | 项目基础架构 | 1 周 | ✓ 完成 |
| Phase 1 | YouTube → MIDI | 2 周 | ⚠ 部分 |
| Phase 2 | MIDI Timeline | 1 周 | ✓ 完成 |
| Phase 3 | 实时音频监听 | 2 周 | ✓ 完成 |
| Phase 4 | 实时跟谱 DTW | 3 周 | ✓ 骨架 |
| Phase 5 | 乐谱显示与滚动 | 2 周 | ⚠ 部分 |
| Phase 6 | 自动翻页系统 | 1 周 | ✗ 未开始 |
| Phase 7 | Electron Linux 离线版 | 1 周 | ✓ 骨架 |
| Phase 8 | OMR 乐谱识别 | 后续 | ✗ 未开始 |

---

## Phase 0：项目基础架构 ✓

**状态：已完成骨架**

### 任务清单

- [x] `frontend/` — React + Vite + TypeScript
- [x] `backend/` — FastAPI + WebSocket
- [x] `ai/` — YouTube pipeline
- [x] `docker-compose.yml` — 全栈开发环境
- [x] `Dockerfile.backend` — Python AI 环境
- [x] `electron/` — Electron 骨架

**交付物**：`localhost:3000` 前端 + `localhost:8000` 后端可运行

---

## Phase 1：YouTube → MIDI Pipeline ⚠

**工期：2 周**

### 1.1 yt-dlp 下载模块

- [ ] `POST /api/youtube/download` — 下载 YouTube 视频音频
- [ ] 支持 best audio quality 自动选择
- [ ] 输出缓存：`data/cache/youtube/{video_id}/audio.wav`
- [ ] 返回 metadata（标题、时长、缩略图）

**API 设计**：
```json
POST /api/youtube/download
Body: {"url": "https://youtube.com/watch?v=..."}
Response: {"videoId": "...", "title": "...", "duration": 180.5, "audioPath": "..."}
```

### 1.2 FFmpeg 音频提取

- [ ] WAV 转换：16kHz / mono / normalize loudness
- [ ] 中间文件缓存策略
- [ ] 进度回调（WebSocket）

### 1.3 钢琴转录模块

- [ ] `piano_transcription_inference` 集成
- [ ] `POST /api/transcribe` — WAV → note events
- [ ] 输出格式：`{pitch, start, end, velocity}`
- [ ] 支持 GPU / CPU 自动切换

**API 设计**：
```json
POST /api/transcribe
Body: {"audioPath": "...", "model": "basic"}
Response: {"notes": [{"pitch": 60, "start": 1.2, "end": 1.8, "velocity": 80}], "duration": 180.5}
```

### 1.4 MIDI 生成

- [ ] `pretty_midi` note events → MIDI 文件
- [ ] 音色预设（钢琴）
- [ ] `data/midi/{score_id}.mid`

### 1.5 Pipeline 整合

- [ ] `POST /api/youtube/transcribe` — 端到端 pipeline
- [ ] 进度 WebSocket 推送
- [ ] 错误恢复与重试
- [ ] 超时处理（>30min 视频）

**API 设计**：
```json
POST /api/youtube/transcribe
Body: {"url": "https://youtube.com/watch?v=..."}
Response: {"status": "done", "midiUrl": "/data/midi/xxx.mid", "metadata": {...}}

WebSocket events:
{"event": "progress", "step": "downloading", "percent": 45}
{"event": "progress", "step": "transcribing", "percent": 80}
{"event": "done", "midiUrl": "/data/midi/xxx.mid"}
```

### 验证测试

- [ ] 测试真实 YouTube 链接（CC licensed）
- [ ] 对比转录输出与原始视频节拍

---

## Phase 2：MIDI Timeline Engine ✓

**状态：已有骨架 `midi_timeline.py` + `chroma_extractor.py`**

### 任务清单

- [ ] `MidiTimeline` 类完善
  - [ ] MIDI → list of (time, pitch) events
  - [ ] Chroma vector 序列生成
  - [ ] Timeline indexing（时间 → chroma）

- [ ] Chroma Timeline 缓存
  - [ ] `.npy` 格式缓存
  - [ ] Memory-mapped array 支持
  - [ ] Lazy loading

- [ ] `GET /api/timeline/{midi_id}`
  - [ ] 返回 `{chromaTimeline: [[0.1,0.3,...], ...], times: [0.0, 0.02, ...]}`

**性能目标**：查询延迟 < 20ms

---

## Phase 3：实时音频监听 ✓

**状态：已有骨架 `audio_listener.py`**

### 任务清单

- [ ] `sounddevice` 麦克风采集
  - [ ] 48kHz / 16bit
  - [ ] Ring buffer（5 秒缓冲）

- [ ] Audio Framing
  - [ ] 50ms frame / 25ms overlap
  - [ ] Hanning window

- [ ] 实时 Chroma 提取
  - [ ] `librosa.feature.chroma_stft`
  - [ ] 推送频率：40fps

- [ ] 降噪
  - [ ] 高通滤波（>30Hz）
  - [ ] 动态阈值（silence detection）

- [ ] WebSocket 实时流
  - [ ] `ws://localhost:8000/ws/audio`
  - [ ] 输出：`{chroma: [0.1,...], volume: 0.45, timestamp: 12345}`

**性能目标**：端到端延迟 < 100ms

---

## Phase 4：实时跟谱 DTW

**工期：3 周（核心阶段）**

### 4.1 Online DTW 算法

- [ ] 实现 `dtw_online()` 函数
  - [ ] 实时 chroma 序列 vs MIDI chroma timeline
  - [ ] Sakoe-Chiba 带约束
  - [ ] 增量更新

- [ ] `ScoreFollower` 类
  - [ ] `update(realtime_chroma)` → position
  - [ ] `get_position()` → `{time, confidence}`

### 4.2 Position Estimation

- [ ] 输出 `{time: 52.3, confidence: 0.82, staffId: "staff_001"}`
- [ ] Staff lookup（MIDI time → staff ID）

### 4.3 Tempo Drift Compensation

- [ ] Rubato 检测（速度变化 > 20%）
- [ ] 自适应窗口宽度

### 4.4 Recovery Strategy

- [ ] 跟丢检测（confidence < 0.3）
- [ ] Jump detection（快速定位候选）
- [ ] Repeat detection（检测重复段）

### 4.5 WebSocket API

- [ ] `POST /api/follow/start` — 开始跟谱 session
- [ ] `WS /ws/follow` — 实时位置推送

**API 设计**：
```json
WS /ws/follow
→ {"type": "audio", "chroma": [0.1,0.3,...], "volume": 0.5}
← {"type": "position", "time": 52.3, "confidence": 0.82, "staffId": "staff_001", "scrollTop": 340}
```

---

## Phase 5：乐谱显示与滚动 ⚠

**状态：后端 staff_detection 完成，前端 SheetView 缺失**

### 5.1 PDF 渲染

- [ ] `pdf.js` 集成 React
- [ ] 分页渲染（当前页预加载下一页）
- [ ] 缩放支持（50%-200%）
- [ ] `GET /api/scores/{score_id}/page/{page_num}` → PNG image

### 5.2 图片渲染

- [ ] Konva.js / Canvas 渲染
- [ ] 支持 PNG/JPG/WebP

### 5.3 Staff 区域坐标叠加

- [ ] 乐谱图片 + staff bounding box 叠加显示（调试模式）
- [ ] 隐藏/显示 staff 边框切换

### 5.4 自动滚动

- [ ] 平滑滚动到当前 staff
- [ ] 预测性滚动（提前半秒）
- [ ] `scrollTop` WebSocket 推送

### 5.5 滚动/翻页 模式切换

- [ ] 滚动模式（continuous scroll）
- [ ] 翻页模式（page turn）
- [ ] 用户可切换

### 5.6 前端路由

- [ ] `/scores` — 琴谱列表
- [ ] `/scores/:id` — 单个琴谱（乐谱 + 跟谱）
- [ ] `/upload` — 上传新琴谱
- [ ] `/pipeline` — YouTube → MIDI 工具

---

## Phase 6：自动翻页系统 ✗

**工期：1 周**

### 6.1 Page Boundary Detection

- [ ] 检测当前页最后一个 staff
- [ ] 阈值：最后一个 staff 的 80% 高度时触发

### 6.2 Predictive Turning

- [ ] 提前量：当前曲速下 1~2 秒
- [ ] 避免突然翻页（平滑减速）

### 6.3 紧急冻结

- [ ] `confidence < 0.4` 时暂停自动翻页
- [ ] 用户手动翻页优先

### 6.4 翻页动画

- [ ] 淡入淡出效果
- [ ] 页码指示器

### 6.5 后端翻页控制

- [ ] `PageTurner` 服务类
- [ ] WebSocket 推送翻页事件

---

## Phase 7：Electron Linux 离线版

**工期：1 周**

### 7.1 Electron Shell

- [ ] 主进程 + 渲染进程分离
- [ ] 系统托盘图标
- [ ] 快捷键（Space=暂停/继续，←→=翻页）

### 7.2 Python Bundling

- [ ] PyInstaller 或 Shiv 打包
- [ ] 后端进程管理

### 7.3 FFmpeg Bundling

- [ ] 静态 FFmpeg binary
- [ ] yt-dlp 打包

### 7.4 安装包

- [ ] AppImage（Linux 通用）
- [ ] deb（Debian/Ubuntu）

### 7.5 本地缓存

- [ ] `~/.local/share/piano-auto-page/`
- [ ] 琴谱、MIDI、缓存分目录

---

## Phase 8：OMR 乐谱识别（后续）

**工期：不定**

### 8.1 图片预处理

- [ ] 倾斜校正
- [ ] 二值化
- [ ] 去噪

### 8.2 Staff Detection（已有基础）

- [ ] 提升检测准确率
- [ ] 支持五线谱线检测

### 8.3 Symbol Recognition

- [ ] 音符检测
- [ ] 休止符检测
- [ ] 升降号检测

### 8.4 MusicXML 输出

- [ ] 音符 + 时值 + 升降号 → MusicXML
- [ ] `pretty_midi` 或 `music21` 生成

### 8.5 MIDI 输出

- [ ] MusicXML → MIDI
- [ ] 速度/拍号设置

---

## 当前最高优先级任务（建议执行顺序）

### 🔴 第一优先级：Phase 1 收尾 + Phase 2 完善

```
1. 补全 ai/youtube_pipeline/pipeline/pipeline.py（缺失）
2. 补全 POST /api/youtube/transcribe 端到端 API
3. 完善 midi_timeline.py chroma caching
4. 测试真实 YouTube → MIDI pipeline
```

### 🟡 第二优先级：Phase 5 前端

```
5. 实现 SheetView.tsx（pdf.js + 滚动）
6. 实现 /scores/:id 页面
7. WebSocket 跟谱位置 → scrollTop 联动
```

### 🟢 第三优先级：Phase 6 自动翻页

```
8. PageTurner 服务
9. 翻页边界检测
10. 紧急冻结逻辑
```

---

## 性能指标（必须达成）

| 指标 | 目标 | 当前状态 |
|------|------|----------|
| 音频延迟 | < 100ms | 待优化 |
| 跟谱延迟 | < 150ms | 骨架完成 |
| 翻页提前量 | 1~2 秒 | 未实现 |
| CPU 占用 | < 30% | 未知 |
| 内存 | < 2GB | 未知 |

---

## 已知缺失文件（必须实现）

| 文件 | 阶段 | 说明 |
|------|------|------|
| `ai/youtube_pipeline/pipeline/pipeline.py` | Phase 1 | Pipeline 整合 |
| `backend/services/page_turner.py` | Phase 6 | 翻页控制 |
| `frontend/src/pages/SheetView.tsx` | Phase 5 | 乐谱显示组件 |
| `frontend/src/pages/ScoreList.tsx` | Phase 5 | 琴谱列表 |
| `frontend/src/pages/Pipeline.tsx` | Phase 1 | YouTube 工具页面 |