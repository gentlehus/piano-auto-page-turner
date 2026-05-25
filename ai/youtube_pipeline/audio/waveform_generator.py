"""
Waveform Generator

Generate waveform images for visualization.
"""

import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from pathlib import Path
from typing import Optional


class WaveformGenerator:
    """Generate waveform PNG images."""

    def generate(
        self,
        audio: np.ndarray,
        sr: int,
        output_path: str,
        figsize: tuple = (10, 2),
        dpi: int = 100,
        color: str = '#1a73e8',
    ) -> str:
        """
        Generate waveform image.

        Args:
            audio: Audio signal
            sr: Sample rate
            output_path: Output PNG path
            figsize: Figure size (inches)
            dpi: DPI
            color: Waveform color

        Returns:
            Output path
        """
        output_path = Path(output_path)
        output_path.parent.mkdir(parents=True, exist_ok=True)

        plt.figure(figsize=figsize, dpi=dpi)

        # Compute time axis
        times = np.arange(len(audio)) / sr

        # Plot waveform
        plt.fill_between(times, audio, color=color, alpha=0.6)
        plt.plot(times, audio, color=color, linewidth=0.5, alpha=0.8)

        plt.xlim(0, times[-1] if len(times) > 0 else 1)
        plt.ylim(-1, 1)
        plt.axis('off')

        plt.tight_layout(pad=0)
        plt.savefig(output_path, transparent=True, bbox_inches='tight', pad_inches=0)
        plt.close()

        return str(output_path)