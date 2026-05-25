import { useState, useCallback, useRef, useEffect } from 'react';

interface ControlPanelProps {
  isListening: boolean;
  volume: number;
  stability: number;
  confidence: number;
  midiLoaded: boolean;
  onToggleListening: () => void;
  onFileUpload: (file: File) => void;
  onYouTubeTranscribe: (url: string) => void;
  onAudioBlobReady?: (blobUrl: string) => void;  // Called synchronously after file selection, before transcription
  onPageChange: (page: number) => void;
  // Chroma from backend (12 pitch classes, updated each frame)
  chroma?: number[];
  // Alignment extras
  uploadState?: {
    loading: boolean;
    error: string | null;
    stage: 'idle' | 'uploading' | 'detecting' | 'ready';
    scoreId: string | null;
    pdfUrl: string | null;
    totalStaffs: number;
  };
  totalStaffs?: number;
}

// Job status from /api/jobs/{job_id}
interface JobInfo {
  job_id: string;
  status: string;
  progress: number;
  stage: string;
  result?: { midi_path?: string; metadata?: Record<string, unknown> };
  error?: string;
  url?: string;
  submitted_at?: string;
}

export default function ControlPanel({
  isListening,
  volume,
  stability,
  confidence,
  midiLoaded,
  onToggleListening,
  onFileUpload,
  onYouTubeTranscribe,
  onAudioBlobReady,
  onPageChange,
  chroma,
  uploadState,
  totalStaffs,
}: ControlPanelProps) {
  const [activeTab, setActiveTab] = useState<'upload' | 'youtube' | 'audio'>('upload');
  const [youtubeUrl, setYoutubeUrl] = useState('');
  const [isTranscribing, setIsTranscribing] = useState(false);
  const [audioTranscribeState, setAudioTranscribeState] = useState<{
    loading: boolean;
    error: string | null;
  }>({ loading: false, error: null });
  const audioFileInputRef = useRef<HTMLInputElement>(null);
  const [activeJob, setActiveJob] = useState<JobInfo | null>(null);
  const [jobList, setJobList] = useState<JobInfo[]>([]);
  const [transcribeError, setTranscribeError] = useState<string | null>(null);
  const fileInputRef = useRef<HTMLInputElement>(null);
  const pollIntervalRef = useRef<ReturnType<typeof setInterval> | null>(null);

  // ── Polling ────────────────────────────────────────────────────────────────

  const stopPolling = useCallback(() => {
    if (pollIntervalRef.current) {
      clearInterval(pollIntervalRef.current);
      pollIntervalRef.current = null;
    }
  }, []);

  const pollJob = useCallback(async (jobId: string) => {
    try {
      const res = await fetch(`/api/jobs/${jobId}`);
      if (!res.ok) return;
      const job: JobInfo = await res.json();
      setActiveJob(job);

      if (job.status === 'completed') {
        stopPolling();
        setIsTranscribing(false);
        setActiveJob(null);
        if (job.result?.midi_path) {
          onYouTubeTranscribe(job.result.midi_path);
        }
      } else if (job.status === 'failed') {
        stopPolling();
        setIsTranscribing(false);
        setTranscribeError(job.error || 'Transcription failed');
      } else if (job.status === 'cancelled') {
        stopPolling();
        setIsTranscribing(false);
        setActiveJob(null);
      }
    } catch {
      // Ignore polling errors
    }
  }, [stopPolling, onYouTubeTranscribe]);

  const startPolling = useCallback((jobId: string) => {
    stopPolling();
    pollJob(jobId);
    pollIntervalRef.current = setInterval(() => pollJob(jobId), 2000);
  }, [pollJob, stopPolling]);

  // Cleanup on unmount
  useEffect(() => () => stopPolling(), [stopPolling]);

  // ── Handlers ───────────────────────────────────────────────────────────────

  const handleFileChange = useCallback(
    (e: React.ChangeEvent<HTMLInputElement>) => {
      const file = e.target.files?.[0];
      if (file) onFileUpload(file);
    },
    [onFileUpload]
  );

  const handleAudioFileChange = useCallback(
    async (e: React.ChangeEvent<HTMLInputElement>) => {
      const file = e.target.files?.[0];
      if (!file) return;

      setAudioTranscribeState({ loading: true, error: null });

      // Create blob URL immediately for playback (before async transcription)
      if (onAudioBlobReady) {
        const blobUrl = URL.createObjectURL(file);
        onAudioBlobReady(blobUrl);
      }

      try {
        const formData = new FormData();
        formData.append('file', file);

        const response = await fetch('/api/audio/transcribe', {
          method: 'POST',
          body: formData,
        });

        const data = await response.json();

        if (response.ok && data.status === 'done' && data.midi_path) {
          setAudioTranscribeState({ loading: false, error: null });
          onYouTubeTranscribe(data.midi_path);
        } else {
          setAudioTranscribeState({
            loading: false,
            error: data.detail || 'Transcription failed',
          });
        }
      } catch (err) {
        setAudioTranscribeState({
          loading: false,
          error: String(err),
        });
      }
    },
    [onYouTubeTranscribe, onAudioBlobReady]
  );

  const handleYoutubeSubmit = useCallback(
    async (e: React.FormEvent) => {
      e.preventDefault();
      if (!youtubeUrl.trim()) return;

      setIsTranscribing(true);
      setTranscribeError(null);
      setActiveJob(null);

      try {
        const response = await fetch('/api/youtube/transcribe', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ url: youtubeUrl }),
        });
        const data = await response.json();

        if (data.status === 'submitted' && data.job_id) {
          // Async job — start polling
          setActiveJob({ job_id: data.job_id, status: 'pending', progress: 0, stage: 'submitting', url: youtubeUrl });
          startPolling(data.job_id);
          // Refresh job list
          fetchJobs();
        } else if (data.status === 'done') {
          // Sync (legacy) — done immediately
          setIsTranscribing(false);
          if (data.midi) onYouTubeTranscribe(data.midi);
        } else if (data.status === 'error') {
          setIsTranscribing(false);
          setTranscribeError(data.error || 'Unknown error');
        }
      } catch (err) {
        setIsTranscribing(false);
        setTranscribeError(String(err));
      }
    },
    [youtubeUrl, onYouTubeTranscribe, startPolling]
  );

  const handleCancel = useCallback(async () => {
    if (!activeJob) return;
    try {
      await fetch(`/api/youtube/cancel/${activeJob.job_id}`, { method: 'POST' });
      stopPolling();
      setIsTranscribing(false);
      setActiveJob(null);
    } catch {
      // Ignore cancel errors
    }
  }, [activeJob, stopPolling]);

  const fetchJobs = useCallback(async () => {
    try {
      const res = await fetch('/api/jobs');
      if (res.ok) {
        const data = await res.json();
        setJobList(data.jobs || []);
      }
    } catch {
      // Ignore
    }
  }, []);

  // ── Progress bar ───────────────────────────────────────────────────────────

  const stageLabel: Record<string, string> = {
    submitting: 'Submitting…',
    downloading: 'Downloading…',
    converting_audio: 'Converting audio…',
    normalizing_audio: 'Normalizing…',
    transcribing: 'Transcribing…',
    processing_notes: 'Processing notes…',
    generating_midi: 'Generating MIDI…',
    generating_chroma: 'Generating chroma…',
    Complete: 'Done!',
  };

  const progressColor =
    activeJob?.status === 'failed' ? '#ef4444'
    : activeJob?.status === 'cancelled' ? '#f97316'
    : '#4ade80';

  return (
    <div style={styles.panel}>
      {/* Audio Status */}
      <div style={styles.section}>
        <h3 style={styles.sectionTitle}>Audio Status</h3>

        <div style={styles.statusRow}>
          <span style={styles.label}>Status:</span>
          <span
            style={{
              ...styles.badge,
              backgroundColor: isListening ? '#4ade80' : '#6b7280',
            }}
          >
            {isListening ? 'Listening' : 'Stopped'}
          </span>
        </div>

        <div style={styles.statusRow}>
          <span style={styles.label}>Volume:</span>
          <div style={styles.volumeBar}>
            <div
              style={{
                ...styles.volumeFill,
                width: `${Math.min(volume * 100, 100)}%`,
                backgroundColor: volume > 0.05 ? '#4ade80' : '#374151',
              }}
            />
          </div>
        </div>

        {isListening && (
          <>
            <div style={styles.statusRow}>
              <span style={styles.label}>Stability:</span>
              <div style={styles.volumeBar}>
                <div
                  style={{
                    ...styles.volumeFill,
                    width: `${Math.min(stability * 100, 100)}%`,
                    backgroundColor: stability > 0.6 ? '#22d3ee' : stability > 0.3 ? '#fbbf24' : '#ef4444',
                  }}
                />
              </div>
            </div>

            {chroma && chroma.length === 12 && (
              <div style={styles.statusRow}>
                <span style={styles.label}>Chroma:</span>
                <div style={styles.chromaBar}>
                  {chroma.map((v, i) => (
                    <div key={i} style={styles.chromaCell}>
                      <div
                        style={{
                          ...styles.chromaFill,
                          height: `${Math.min(v * 100, 100)}%`,
                        }}
                      />
                      <span style={styles.chromaLabel}>
                        {['C','C#','D','D#','E','F','F#','G','G#','A','A#','B'][i]}
                      </span>
                    </div>
                  ))}
                </div>
              </div>
            )}
          </>
        )}

        <div style={styles.statusRow}>
          <span style={styles.label}>Confidence:</span>
          <span>{confidence > 0 ? `${(confidence * 100).toFixed(0)}%` : '--'}</span>
        </div>

        <button
          onClick={onToggleListening}
          disabled={!midiLoaded}
          style={{
            ...styles.button,
            ...(isListening ? styles.buttonActive : {}),
            ...(!midiLoaded ? styles.buttonDisabled : {}),
          }}
        >
          {isListening ? '⏹ Stop Listening' : '🎹 Start Listening'}
        </button>
      </div>

      {/* File Upload Tabs */}
      <div style={styles.section}>
        <h3 style={styles.sectionTitle}>Load Score</h3>

        <div style={styles.tabs}>
          <button
            onClick={() => setActiveTab('upload')}
            style={{
              ...styles.tab,
              ...(activeTab === 'upload' ? styles.tabActive : {}),
            }}
          >
            Upload File
          </button>
          <button
            onClick={() => {
              setActiveTab('youtube');
              fetchJobs();
            }}
            style={{
              ...styles.tab,
              ...(activeTab === 'youtube' ? styles.tabActive : {}),
            }}
          >
            YouTube
          </button>
          <button
            onClick={() => setActiveTab('audio')}
            style={{
              ...styles.tab,
              ...(activeTab === 'audio' ? styles.tabActive : {}),
            }}
          >
            Audio
          </button>
        </div>

        {activeTab === 'upload' && (
          <div>
            {/* Upload status banner */}
            {uploadState && uploadState.stage !== 'idle' && (
              <div style={{
                padding: '0.6rem 0.75rem',
                marginBottom: '0.5rem',
                borderRadius: '8px',
                backgroundColor: uploadState.error
                  ? 'rgba(239,68,68,0.1)'
                  : uploadState.stage === 'ready'
                  ? 'rgba(74,222,128,0.1)'
                  : 'rgba(59,130,246,0.1)',
                border: `1px solid ${uploadState.error ? 'rgba(239,68,68,0.3)' : uploadState.stage === 'ready' ? 'rgba(74,222,128,0.3)' : 'rgba(59,130,246,0.3)'}`,
                fontSize: '0.8rem',
                color: uploadState.error ? '#fca5a5' : uploadState.stage === 'ready' ? '#86efac' : '#93c5fd',
              }}>
                {uploadState.stage === 'uploading' && '⬆ Uploading score…'}
                {uploadState.stage === 'detecting' && `🎼 Detecting ${uploadState.totalStaffs > 0 ? uploadState.totalStaffs + ' ' : ''}staffs…`}
                {uploadState.stage === 'ready' && uploadState.totalStaffs > 0 && `✓ ${uploadState.totalStaffs} staffs detected`}
                {uploadState.error && `✕ ${uploadState.error}`}
              </div>
            )}

            {/* Drop zone */}
            <div
              style={{
                ...styles.dropZone,
                ...(uploadState?.loading ? { opacity: 0.6, pointerEvents: 'none' } : {}),
              }}
              onDrop={(e) => {
                e.preventDefault();
                const file = e.dataTransfer.files?.[0];
                if (file && !uploadState?.loading) onFileUpload(file);
              }}
              onDragOver={(e) => e.preventDefault()}
              onClick={() => {
                if (!uploadState?.loading) fileInputRef.current?.click();
              }}
            >
              <input
                ref={fileInputRef}
                type="file"
                accept="image/*,.pdf"
                onChange={handleFileChange}
                style={{ display: 'none' }}
              />
              <div style={styles.dropZoneIcon}>📄</div>
              <div>{uploadState?.loading ? 'Processing…' : 'Drop score file here or click to upload'}</div>
              <div style={styles.dropZoneHint}>Supports: PDF, PNG, JPG, WebP</div>
            </div>
          </div>
        )}

        {activeTab === 'youtube' && (
          <div style={styles.form}>
            <input
              type="text"
              value={youtubeUrl}
              onChange={(e) => setYoutubeUrl(e.target.value)}
              placeholder="Paste YouTube URL…"
              style={styles.input}
            />
            <button
              type="button"
              onClick={handleYoutubeSubmit}
              disabled={isTranscribing || !youtubeUrl.trim()}
              style={{
                ...styles.button,
                ...(!youtubeUrl.trim() ? styles.buttonDisabled : {}),
              }}
            >
              {isTranscribing ? '⏳ Transcribing…' : '🎬 Transcribe'}
            </button>

            {/* Progress display */}
            {isTranscribing && activeJob && (
              <div style={styles.progressContainer}>
                <div style={styles.progressHeader}>
                  <span style={{ color: '#94a3b8', fontSize: '0.75rem' }}>
                    {stageLabel[activeJob.stage] || activeJob.stage || 'Processing…'}
                  </span>
                  <span style={{ color: '#94a3b8', fontSize: '0.75rem' }}>
                    {activeJob.progress ?? 0}%
                  </span>
                </div>
                <div style={styles.progressTrack}>
                  <div
                    style={{
                      ...styles.progressFill,
                      width: `${activeJob.progress ?? 0}%`,
                      backgroundColor: progressColor,
                    }}
                  />
                </div>
                <button
                  type="button"
                  onClick={handleCancel}
                  style={styles.cancelBtn}
                >
                  Cancel
                </button>
              </div>
            )}

            {/* Error display */}
            {transcribeError && (
              <div style={styles.errorBox}>
                <span>⚠ {transcribeError}</span>
                <button
                  type="button"
                  onClick={() => setTranscribeError(null)}
                  style={styles.dismissBtn}
                >
                  ✕
                </button>
              </div>
            )}

            {/* Job history */}
            {jobList.length > 0 && (
              <div style={styles.jobList}>
                <div style={styles.jobListTitle}>Recent Jobs</div>
                {jobList.slice(0, 5).map((job) => (
                  <div
                    key={job.job_id}
                    style={{
                      ...styles.jobItem,
                      opacity: job.job_id === activeJob?.job_id ? 1 : 0.7,
                    }}
                  >
                    <span
                      style={{
                        ...styles.jobDot,
                        backgroundColor:
                          job.status === 'completed' ? '#4ade80'
                          : job.status === 'failed' ? '#ef4444'
                          : job.status === 'cancelled' ? '#f97316'
                          : '#3b82f6',
                      }}
                    />
                    <span style={styles.jobUrl} title={job.url}>
                      {job.url ? job.url.slice(0, 30) + (job.url.length > 30 ? '…' : '') : job.job_id.slice(0, 8)}
                    </span>
                    <span style={styles.jobStatus}>
                      {job.status === 'completed' ? `${job.progress ?? 100}%` : job.status}
                    </span>
                  </div>
                ))}
              </div>
            )}
          </div>
        )}

        {activeTab === 'audio' && (
          <div>
            {/* Status banner */}
            {audioTranscribeState.loading && (
              <div style={{
                padding: '0.6rem 0.75rem',
                marginBottom: '0.5rem',
                borderRadius: '8px',
                backgroundColor: 'rgba(59,130,246,0.1)',
                border: '1px solid rgba(59,130,246,0.3)',
                fontSize: '0.8rem',
                color: '#93c5fd',
              }}>
                🎵 Transcribing audio file…
              </div>
            )}

            {audioTranscribeState.error && (
              <div style={{
                padding: '0.6rem 0.75rem',
                marginBottom: '0.5rem',
                borderRadius: '8px',
                backgroundColor: 'rgba(239,68,68,0.1)',
                border: '1px solid rgba(239,68,68,0.3)',
                fontSize: '0.8rem',
                color: '#fca5a5',
              }}>
                ✕ {audioTranscribeState.error}
              </div>
            )}

            {/* Audio file drop zone */}
            <div
              style={{
                ...styles.dropZone,
                ...(audioTranscribeState.loading ? { opacity: 0.6, pointerEvents: 'none' } : {}),
              }}
              onDrop={(e) => {
                e.preventDefault();
                const file = e.dataTransfer.files?.[0];
                if (file && !audioTranscribeState.loading) {
                  const input = audioFileInputRef.current;
                  if (input) {
                    const dt = new DataTransfer();
                    dt.items.add(file);
                    input.files = dt.files;
                    input.dispatchEvent(new Event('change', { bubbles: true }));
                  }
                }
              }}
              onDragOver={(e) => e.preventDefault()}
              onClick={() => {
                if (!audioTranscribeState.loading) audioFileInputRef.current?.click();
              }}
            >
              <input
                ref={audioFileInputRef}
                type="file"
                accept="audio/*,.wav,.mp3,.flac,.m4a,.ogg,.aac"
                onChange={handleAudioFileChange}
                style={{ display: 'none' }}
              />
              <div style={styles.dropZoneIcon}>🎵</div>
              <div>{audioTranscribeState.loading ? 'Processing…' : 'Drop audio file here or click to upload'}</div>
              <div style={styles.dropZoneHint}>Supports: WAV, MP3, FLAC, M4A, OGG, AAC</div>
            </div>
          </div>
        )}
      </div>

      {/* MIDI Status */}
      {midiLoaded && (
        <div style={styles.section}>
          <h3 style={styles.sectionTitle}>MIDI Loaded ✓</h3>
          <p style={styles.hint}>Score following is ready. Start listening to begin.</p>
        </div>
      )}
    </div>
  );
}

const styles: Record<string, React.CSSProperties> = {
  panel: {
    width: '320px',
    backgroundColor: '#16213e',
    padding: '1rem',
    overflowY: 'auto',
    borderLeft: '1px solid #0f3460',
  },
  section: {
    marginBottom: '1.5rem',
  },
  sectionTitle: {
    fontSize: '0.875rem',
    fontWeight: 600,
    color: '#e94560',
    marginBottom: '0.75rem',
    textTransform: 'uppercase',
    letterSpacing: '0.05em',
  },
  statusRow: {
    display: 'flex',
    justifyContent: 'space-between',
    alignItems: 'center',
    marginBottom: '0.5rem',
    fontSize: '0.875rem',
  },
  label: {
    color: '#94a3b8',
  },
  badge: {
    padding: '0.25rem 0.75rem',
    borderRadius: '9999px',
    fontSize: '0.75rem',
    fontWeight: 500,
    color: 'white',
  },
  volumeBar: {
    width: '120px',
    height: '8px',
    backgroundColor: '#0f3460',
    borderRadius: '4px',
    overflow: 'hidden',
  },
  volumeFill: {
    height: '100%',
    backgroundColor: '#4ade80',
    transition: 'width 0.1s',
  },
  chromaBar: {
    display: 'flex',
    gap: '2px',
    height: '40px',
    alignItems: 'flex-end',
    flex: 1,
  },
  chromaCell: {
    display: 'flex',
    flexDirection: 'column',
    alignItems: 'center',
    flex: 1,
    height: '100%',
  },
  chromaFill: {
    width: '100%',
    backgroundColor: '#e94560',
    transition: 'height 0.08s',
    borderRadius: '2px 2px 0 0',
    minHeight: '2px',
  },
  chromaLabel: {
    fontSize: '0.45rem',
    color: '#64748b',
    marginTop: '2px',
  },
  button: {
    width: '100%',
    padding: '0.75rem 1rem',
    marginTop: '0.5rem',
    backgroundColor: '#e94560',
    color: 'white',
    border: 'none',
    borderRadius: '8px',
    fontSize: '0.875rem',
    fontWeight: 500,
    cursor: 'pointer',
    transition: 'background-color 0.2s',
  },
  buttonActive: {
    backgroundColor: '#dc2626',
  },
  buttonDisabled: {
    backgroundColor: '#4b5563',
    cursor: 'not-allowed',
    opacity: 0.6,
  },
  tabs: {
    display: 'flex',
    gap: '0.5rem',
    marginBottom: '0.75rem',
  },
  tab: {
    flex: 1,
    padding: '0.5rem',
    backgroundColor: 'transparent',
    color: '#94a3b8',
    border: '1px solid #0f3460',
    borderRadius: '6px',
    fontSize: '0.75rem',
    cursor: 'pointer',
  },
  tabActive: {
    backgroundColor: '#0f3460',
    color: 'white',
  },
  dropZone: {
    padding: '2rem 1rem',
    border: '2px dashed #0f3460',
    borderRadius: '8px',
    textAlign: 'center',
    cursor: 'pointer',
    transition: 'border-color 0.2s',
  },
  dropZoneIcon: {
    fontSize: '2rem',
    marginBottom: '0.5rem',
  },
  dropZoneHint: {
    fontSize: '0.75rem',
    color: '#6b7280',
    marginTop: '0.5rem',
  },
  form: {
    display: 'flex',
    flexDirection: 'column',
    gap: '0.5rem',
  },
  input: {
    padding: '0.75rem',
    backgroundColor: '#0f3460',
    border: '1px solid #1e4d7b',
    borderRadius: '8px',
    color: 'white',
    fontSize: '0.875rem',
  },
  hint: {
    fontSize: '0.75rem',
    color: '#4ade80',
  },
  // Progress bar
  progressContainer: {
    marginTop: '0.5rem',
    padding: '0.75rem',
    backgroundColor: '#0f3460',
    borderRadius: '8px',
  },
  progressHeader: {
    display: 'flex',
    justifyContent: 'space-between',
    marginBottom: '0.4rem',
  },
  progressTrack: {
    height: '6px',
    backgroundColor: '#1e4d7b',
    borderRadius: '3px',
    overflow: 'hidden',
  },
  progressFill: {
    height: '100%',
    borderRadius: '3px',
    transition: 'width 0.4s ease',
  },
  cancelBtn: {
    width: '100%',
    marginTop: '0.5rem',
    padding: '0.4rem',
    backgroundColor: 'transparent',
    border: '1px solid #ef4444',
    borderRadius: '6px',
    color: '#ef4444',
    fontSize: '0.75rem',
    cursor: 'pointer',
  },
  // Error
  errorBox: {
    display: 'flex',
    justifyContent: 'space-between',
    alignItems: 'center',
    padding: '0.5rem 0.75rem',
    backgroundColor: 'rgba(239,68,68,0.1)',
    border: '1px solid #ef4444',
    borderRadius: '6px',
    fontSize: '0.75rem',
    color: '#fca5a5',
  },
  dismissBtn: {
    background: 'none',
    border: 'none',
    color: '#fca5a5',
    cursor: 'pointer',
    fontSize: '0.875rem',
    padding: '0 0.25rem',
  },
  // Job list
  jobList: {
    marginTop: '0.5rem',
  },
  jobListTitle: {
    fontSize: '0.7rem',
    color: '#6b7280',
    textTransform: 'uppercase',
    letterSpacing: '0.05em',
    marginBottom: '0.4rem',
  },
  jobItem: {
    display: 'flex',
    alignItems: 'center',
    gap: '0.5rem',
    padding: '0.3rem 0',
    fontSize: '0.75rem',
    borderBottom: '1px solid #0f3460',
  },
  jobDot: {
    width: '6px',
    height: '6px',
    borderRadius: '50%',
    flexShrink: 0,
  },
  jobUrl: {
    flex: 1,
    color: '#94a3b8',
    overflow: 'hidden',
    textOverflow: 'ellipsis',
    whiteSpace: 'nowrap',
  },
  jobStatus: {
    color: '#64748b',
    flexShrink: 0,
  },
};