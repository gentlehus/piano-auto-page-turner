import { useRef, useEffect, useState } from 'react';
import { Stage, Layer, Image as KonvaImage, Rect, Group } from 'react-konva';
import type { ScorePosition } from '../types';

interface ScoreViewerProps {
  currentPage: number;
  totalPages: number;
  scoreImage: string | null;
  currentPosition: ScorePosition | null;
}

export default function ScoreViewer({
  currentPage,
  totalPages,
  scoreImage,
  currentPosition,
}: ScoreViewerProps) {
  const containerRef = useRef<HTMLDivElement>(null);
  const [dimensions, setDimensions] = useState({ width: 800, height: 600 });
  const [image, setImage] = useState<HTMLImageElement | null>(null);

  // Handle container resize
  useEffect(() => {
    const updateDimensions = () => {
      if (containerRef.current) {
        setDimensions({
          width: containerRef.current.clientWidth,
          height: containerRef.current.clientHeight,
        });
      }
    };

    updateDimensions();
    window.addEventListener('resize', updateDimensions);
    return () => window.removeEventListener('resize', updateDimensions);
  }, []);

  // Load score image
  useEffect(() => {
    if (!scoreImage) {
      setImage(null);
      return;
    }

    const img = new window.Image();
    img.src = scoreImage;
    img.onload = () => setImage(img);
  }, [scoreImage]);

  // Calculate highlight position based on current position
  const highlightBox = currentPosition?.bbox
    ? {
        x: currentPosition.bbox[0],
        y: currentPosition.bbox[1],
        width: currentPosition.bbox[2],
        height: currentPosition.bbox[3],
      }
    : null;

  return (
    <div
      ref={containerRef}
      style={{
        width: '100%',
        height: '100%',
        backgroundColor: '#f5f5f5',
        display: 'flex',
        alignItems: 'center',
        justifyContent: 'center',
        overflow: 'hidden',
      }}
    >
      <Stage width={dimensions.width} height={dimensions.height}>
        <Layer>
          {/* Score Image */}
          {image && (
            <KonvaImage
              image={image}
              x={0}
              y={0}
              width={dimensions.width}
              height={dimensions.height}
              opacity={1}
            />
          )}

          {/* Placeholder when no image */}
          {!image && (
            <Rect
              x={0}
              y={0}
              width={dimensions.width}
              height={dimensions.height}
              fill="#e5e5e5"
            />
          )}

          {/* Current Position Highlight */}
          {highlightBox && (
            <Group>
              <Rect
                x={highlightBox.x}
                y={highlightBox.y}
                width={highlightBox.width}
                height={highlightBox.height}
                fill="rgba(233, 69, 96, 0.3)"
                stroke="#e94560"
                strokeWidth={2}
                cornerRadius={4}
              />
            </Group>
          )}
        </Layer>
      </Stage>

      {/* Page Indicator */}
      <div
        style={{
          position: 'absolute',
          bottom: '20px',
          left: '50%',
          transform: 'translateX(-50%)',
          backgroundColor: 'rgba(0, 0, 0, 0.7)',
          color: 'white',
          padding: '0.5rem 1rem',
          borderRadius: '20px',
          fontSize: '0.875rem',
        }}
      >
        Page {currentPage} of {totalPages}
      </div>

      {/* No Score Placeholder */}
      {!scoreImage && !image && (
        <div
          style={{
            position: 'absolute',
            textAlign: 'center',
            color: '#666',
          }}
        >
          <div style={{ fontSize: '3rem', marginBottom: '1rem' }}>🎼</div>
          <div>Upload a score or transcribe from YouTube</div>
        </div>
      )}
    </div>
  );
}