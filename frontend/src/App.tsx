import { useState, useEffect, useCallback, useRef } from 'react';
import { useAlignmentStore } from './alignment/store/alignmentStore';
import { useAlignment } from './alignment/hooks/useAlignment';
import { uploadScore, detectStaffs } from './alignment/services/scoreApi';
import ScoreViewer from './components/ScoreViewer';
import ControlPanel from './components/ControlPanel';
import { PdfViewer } from './alignment/components/PdfViewer';
import { AlignmentToolbar } from './alignment/components/AlignmentToolbar';
import { PlaybackControls } from './alignment/components/PlaybackControls';
import { MappingPanel } from './alignment/components/MappingPanel';
import { MidiTimeline } from './alignment/components/MidiTimeline';
import { useWebSocket } from './hooks/useWebSocket';
import type { ScorePosition, AudioState } from './types';

function App() {
  const [currentPosition, setCurrentPosition] = useState<ScorePosition | null>(null);
  const [audioState, setAudioState] = useState<AudioState>({
    isListening: false,
    volume: 0,
    stability: 0,
    confidence: 0,
  });
  const [currentPage, setCurrentPage] = useState(1);
  const [totalPages, setTotalPages] = useState(1);
  const [scoreImage, setScoreImage] = useState<string | null>(null);
  const [midiLoaded, setMidiLoaded] = useState(false);
  const [midiDuration, setMidiDuration] = useState(0);
  const [activeTab, setActiveTab] = useState<'following' | 'alignment'>('alignment');
  // Track first MIDI load (not subsequent audio changes)
  const midiLoadedRef = useRef(false);

  // Alignment store
  const { project, staffs, setProject, setStaffs, setCurrentPage: setStorePage, setCurrentTime, playback } =
    useAlignmentStore();

  // Derive WebSocket URL from current page origin so LAN access works
  // e.g. page at http://192.168.1.11:5173 → ws://192.168.1.11:8000/ws
  const wsUrl = import.meta.env.VITE_WS_URL
    || `${window.location.protocol === 'https:' ? 'wss' : 'ws'}://${window.location.hostname}:8000/ws`;
  const { isConnected, sendMessage, lastMessage } = useWebSocket(wsUrl);

  // Handle WebSocket messages
  useEffect(() => {
    if (!lastMessage) return;

    try {
      const data = JSON.parse(lastMessage);

      switch (data.type) {
        case 'position_update':
          const payload = data.payload;
          setCurrentPosition(payload);
          setCurrentTime(payload.time); // Sync to store for useAutoScroll
          // Auto page turning based on alignment data
          let page = payload.page;
          if (page === undefined && project?.alignments?.length) {
            // Find latest alignment with time <= current time
            const as = project.alignments;
            for (let i = as.length - 1; i >= 0; i--) {
              const a = as[i];
              if (a.midiTime <= payload.time) {
                const staff = staffs.find(s => s.id === a.staffId);
                if (staff) page = staff.page;
                break;
              }
            }
          }
          if (page !== undefined && page !== currentPage) {
            handlePageChange(page);
          }
          break;
        case 'audio_state':
          setAudioState(prev => ({
            ...prev,
            isListening: data.payload.isListening ?? prev.isListening,
            volume: data.payload.volume ?? prev.volume,
            stability: data.payload.stability ?? prev.stability,
            confidence: data.payload.confidence ?? prev.confidence,
          }));
          break;
        case 'chroma_update':
          setAudioState(prev => ({
            ...prev,
            volume: data.payload.volume ?? prev.volume,
            stability: data.payload.stability ?? prev.stability,
            chroma: data.payload.chroma ?? prev.chroma,
          }));
          break;
        case 'midi_loaded':
          setMidiLoaded(true);
          setMidiDuration(data.payload.duration ?? 0);
          setTotalPages(data.payload.totalPages || 1);
          // Update project with MIDI duration
          if (data.payload.duration) {
            useAlignmentStore.getState().updateProjectMetadata({ midiDuration: data.payload.duration });
          }
          midiLoadedRef.current = true;
          break;
        case 'error':
          console.error('Server error:', data.payload);
          break;
      }
    } catch (e) {
      console.error('Failed to parse WebSocket message:', e);
    }
  }, [lastMessage]);

  // ── Score Upload & Staff Detection ─────────────────────────────────────

  const [uploadState, setUploadState] = useState<{
    loading: boolean;
    error: string | null;
    stage: 'idle' | 'uploading' | 'detecting' | 'ready';
    scoreId: string | null;
    pdfUrl: string | null;
    totalStaffs: number;
  }>({ loading: false, error: null, stage: 'idle', scoreId: null, pdfUrl: null, totalStaffs: 0 });

  const handleScoreUpload = useCallback(async (file: File) => {
    setUploadState({ loading: true, error: null, stage: 'uploading', scoreId: null, pdfUrl: null, totalStaffs: 0 });

    try {
      // Step 1: Upload score file
      const uploadResult = await uploadScore(file);

      setUploadState(s => ({ ...s, stage: 'detecting' }));

      // Step 2: Detect staffs (all pages for PDF)
      const detectAllPages = uploadResult.type === 'pdf';
      const detectResult = await detectStaffs(uploadResult.id, detectAllPages);

      // Step 3: Build project and store
      const now = new Date().toISOString();
      const newProject = {
        id: uploadResult.id,
        scoreId: uploadResult.id,
        pdfUrl: uploadResult.url,
        midiUrl: '',
        staffs: [],
        alignments: [],
        metadata: {
          totalPages: uploadResult.type === 'pdf' ? detectResult.staffs.reduce((max, s) => Math.max(max, s.page), 0) : 1,
          midiDuration: 0,
          createdAt: now,
          updatedAt: now,
          version: '0.1.0',
        },
      };

      setProject(newProject);
      setStaffs(detectResult.staffs.map(s => ({
        id: s.id,
        page: s.page,
        bbox: s.bbox,
      })));

      setUploadState({
        loading: false,
        error: null,
        stage: 'ready',
        scoreId: uploadResult.id,
        pdfUrl: uploadResult.url,
        totalStaffs: detectResult.totalStaffs,
      });

      // Also update legacy ScoreViewer state for the following tab
      if (uploadResult.type === 'image') {
        setScoreImage(uploadResult.url);
        setTotalPages(1);
      } else {
        setTotalPages(newProject.metadata.totalPages);
        setScoreImage(null); // PDF is handled by PdfViewer
      }

    } catch (err) {
      const msg = err instanceof Error ? err.message : String(err);
      setUploadState({ loading: false, error: msg, stage: 'idle', scoreId: null, pdfUrl: null, totalStaffs: 0 });
      console.error('Score upload/detection failed:', err);
    }
  }, [setProject, setStaffs]);

  // Sync page changes from alignmentStore back to local state (for Score Following tab)
  useEffect(() => {
    if (project) {
      setCurrentPage(1);
      setStorePage(1);
    }
  }, [project, setStorePage]);

  const handlePageChange = useCallback((page: number) => {
    setCurrentPage(page);
    setStorePage(page);
  }, [setStorePage]);

  const handleAudioBlobReady = useCallback((blobUrl: string) => {
    // Store the blob URL for HTMLAudioElement playback
    useAlignmentStore.getState().setAudioPlaybackUrl(blobUrl);
  }, []);

  const handleYouTubeTranscribe = useCallback(async (midiPath: string) => {
    if (!midiPath) return;
    try {
      // Optimistic set removed - will be set via WebSocket 'midi_loaded' message
      sendMessage({ type: 'load_midi', payload: { path: midiPath } });
    } catch (e) {
      console.error('Failed to load MIDI:', e);
    }
  }, [sendMessage]);

  const toggleListening = useCallback(() => {
    sendMessage({
      type: audioState.isListening ? 'stop_listening' : 'start_listening',
      payload: {},
    });
  }, [audioState.isListening, sendMessage]);

  // ── Alignment ───────────────────────────────────────────────────────────

  const { addAlignmentAtCurrent } = useAlignment();

  const handleAddAlignment = useCallback((staffId: string) => {
    addAlignmentAtCurrent(staffId);
  }, [addAlignmentAtCurrent]);

  // ── Auto Align ──────────────────────────────────────────────────────────
  const generateAutoAlignments = useAlignmentStore(s => s.generateAutoAlignments);

  const handleAutoAlign = useCallback(() => {
    if (staffs.length === 0) return;
    const count = generateAutoAlignments(midiDuration);
    console.log(`[AutoAlign] Created ${count} alignment points (duration=${midiDuration.toFixed(1)}s)`);
  }, [generateAutoAlignments, midiDuration, staffs.length]);

  // Auto-align when both score is ready and MIDI is loaded for the first time
  useEffect(() => {
    if (
      uploadState.stage === 'ready' &&
      midiLoadedRef.current &&
      midiDuration > 0 &&
      staffs.length > 0
    ) {
      midiLoadedRef.current = false; // prevent re-trigger on MIDI re-loads
      const count = generateAutoAlignments(midiDuration);
      console.log(`[AutoAlign] Auto-aligned ${count} staffs across ${midiDuration.toFixed(1)}s`);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [uploadState.stage, midiLoaded, midiDuration]);

  // ── Render ──────────────────────────────────────────────────────────────

  return (
    <div style={styles.container}>
      {/* Header */}
      <header style={styles.header}>
        <h1 style={styles.title}>Piano Auto Page Turner</h1>
        <div style={styles.headerRight}>
          {/* Tab switcher */}
          <div style={styles.tabs}>
            <button
              onClick={() => setActiveTab('alignment')}
              style={{ ...styles.tab, ...(activeTab === 'alignment' ? styles.tabActive : {}) }}
            >
              Alignment
            </button>
            <button
              onClick={() => setActiveTab('following')}
              style={{ ...styles.tab, ...(activeTab === 'following' ? styles.tabActive : {}) }}
            >
              Score Following
            </button>
          </div>
          <div style={styles.status}>
            <span
              style={{
                ...styles.statusDot,
                backgroundColor: isConnected ? '#4ade80' : '#ef4444',
              }}
            />
            {isConnected ? 'Connected' : 'Disconnected'}
          </div>
        </div>
      </header>

      {/* Main Content */}
      <main style={styles.main}>
        {/* Score Viewer Area */}
        <div style={styles.scoreArea}>

          {/* Alignment tab: toolbar + PDF + controls */}
          {activeTab === 'alignment' && (
            <div style={{ display: 'flex', flexDirection: 'column', width: '100%', height: '100%', overflow: 'hidden' }}>
              {/* Alignment toolbar */}
              <AlignmentToolbar onAutoAlign={handleAutoAlign} />

              {/* Main alignment workspace */}
              {(uploadState.stage === 'ready' || project) ? (
                <div style={{ display: 'flex', flex: 1, overflow: 'hidden' }}>
                  {/* PDF + timeline (left, fills space) */}
                  <div style={{ flex: 1, display: 'flex', flexDirection: 'column', overflow: 'hidden' }}>
                    <PdfViewer
                      onStaffClick={handleAddAlignment}
                    />
                    <MidiTimeline />
                  </div>

                  {/* Right sidebar: playback + mappings */}
                  <div style={{
                    width: 260,
                    flexShrink: 0,
                    borderLeft: '1px solid #0f3460',
                    background: '#0f172a',
                    display: 'flex',
                    flexDirection: 'column',
                    overflow: 'hidden',
                  }}>
                    <div style={{ padding: '10px 12px', borderBottom: '1px solid #1e293b' }}>
                      <div style={{ color: '#94a3b8', fontSize: '0.7rem', fontWeight: 600, textTransform: 'uppercase', letterSpacing: '0.05em', marginBottom: 8 }}>
                        Playback
                      </div>
                      {playback?.audioPlaybackUrl ? (
                        <PlaybackControls />
                      ) : (
                        <div style={{ color: '#475569', fontSize: 11, padding: '4px 0' }}>
                          Upload audio to enable playback
                        </div>
                      )}
                    </div>
                    <div style={{ flex: 1, overflow: 'auto', padding: '10px 12px' }}>
                      <MappingPanel />
                    </div>
                  </div>
                </div>
              ) : (
                <div style={styles.alignmentEmpty}>
                  <div style={styles.alignmentEmptyIcon}>🎼</div>
                  <div style={styles.alignmentEmptyTitle}>Score Alignment</div>
                  <div style={styles.alignmentEmptyHint}>
                    {uploadState.stage === 'idle' && 'Upload a PDF or image score to begin'}
                    {uploadState.stage === 'uploading' && 'Uploading score…'}
                    {uploadState.stage === 'detecting' && `Detecting staffs…`}
                    {uploadState.error && <span style={styles.errorText}>{uploadState.error}</span>}
                  </div>
                  </div>
              )}
            </div>
          )}

          {/* Score Following tab: simple image viewer */}
          {activeTab === 'following' && (
            <ScoreViewer
              currentPage={currentPage}
              totalPages={totalPages}
              scoreImage={scoreImage}
              currentPosition={currentPosition}
            />
          )}
        </div>

        {/* Control Panel — unified */}
        <ControlPanel
          isListening={audioState.isListening}
          volume={audioState.volume}
          stability={audioState.stability}
          confidence={audioState.confidence}
          midiLoaded={midiLoaded}
          onToggleListening={toggleListening}
          onFileUpload={handleScoreUpload}
          onYouTubeTranscribe={handleYouTubeTranscribe}
          onAudioBlobReady={handleAudioBlobReady}
          onPageChange={handlePageChange}
          chroma={audioState.chroma}
          // Alignment extras
          uploadState={uploadState}
          totalStaffs={staffs.length}
        />
      </main>

      {/* Footer */}
      <footer style={styles.footer}>
        <span>Latency: {currentPosition?.latency?.toFixed(0) || 0}ms</span>
        <span>Confidence: {((currentPosition?.confidence || 0) * 100).toFixed(0)}%</span>
        {staffs.length > 0 && <span>Staffs: {staffs.length}</span>}
      </footer>
    </div>
  );
}

const styles: Record<string, React.CSSProperties> = {
  container: {
    display: 'flex',
    flexDirection: 'column',
    height: '100vh',
    backgroundColor: '#1a1a2e',
  },
  header: {
    display: 'flex',
    justifyContent: 'space-between',
    alignItems: 'center',
    padding: '0.75rem 2rem',
    backgroundColor: '#16213e',
    borderBottom: '1px solid #0f3460',
  },
  title: {
    fontSize: '1.25rem',
    fontWeight: 600,
    color: '#e94560',
    margin: 0,
  },
  headerRight: {
    display: 'flex',
    alignItems: 'center',
    gap: '1rem',
  },
  tabs: {
    display: 'flex',
    gap: '0.25rem',
  },
  tab: {
    padding: '0.4rem 0.9rem',
    backgroundColor: 'transparent',
    color: '#94a3b8',
    border: '1px solid transparent',
    borderRadius: '6px',
    fontSize: '0.8rem',
    cursor: 'pointer',
  },
  tabActive: {
    backgroundColor: '#0f3460',
    color: 'white',
    border: '1px solid #1e40af',
  },
  status: {
    display: 'flex',
    alignItems: 'center',
    gap: '0.5rem',
    fontSize: '0.8rem',
    color: '#94a3b8',
  },
  statusDot: {
    width: '8px',
    height: '8px',
    borderRadius: '50%',
  },
  main: {
    flex: 1,
    display: 'flex',
    overflow: 'hidden',
  },
  scoreArea: {
    flex: 1,
    position: 'relative',
    overflow: 'hidden',
  },
  footer: {
    display: 'flex',
    justifyContent: 'flex-end',
    gap: '2rem',
    padding: '0.5rem 2rem',
    backgroundColor: '#16213e',
    borderTop: '1px solid #0f3460',
    fontSize: '0.75rem',
    color: '#94a3b8',
  },
  alignmentEmpty: {
    width: '100%',
    height: '100%',
    display: 'flex',
    flexDirection: 'column',
    alignItems: 'center',
    justifyContent: 'center',
    color: '#94a3b8',
    backgroundColor: '#1a1a2e',
  },
  alignmentEmptyIcon: {
    fontSize: '4rem',
    marginBottom: '1rem',
  },
  alignmentEmptyTitle: {
    fontSize: '1.25rem',
    fontWeight: 600,
    color: '#e2e8f0',
    marginBottom: '0.5rem',
  },
  alignmentEmptyHint: {
    fontSize: '0.875rem',
    color: '#64748b',
    textAlign: 'center',
  },
  errorText: {
    color: '#ef4444',
  },
  detectionResult: {
    marginTop: '1rem',
    padding: '0.5rem 1rem',
    backgroundColor: 'rgba(74, 222, 128, 0.1)',
    border: '1px solid rgba(74, 222, 128, 0.3)',
    borderRadius: '8px',
    color: '#4ade80',
    fontSize: '0.875rem',
  },
};

export default App;