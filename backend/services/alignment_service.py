"""
Alignment Service

Persist alignment projects to disk.
"""

import json
import logging
import os
from pathlib import Path
from typing import Dict, List, Any, Optional, Tuple

logger = logging.getLogger(__name__)


class AlignmentService:
    """Save and load alignment projects."""

    def __init__(self, data_dir: str = None):
        if data_dir is None:
            base = os.environ.get("DATA_DIR", "data")
            data_dir = os.path.join(base, "alignments")
        self.data_dir = Path(data_dir)
        self.data_dir.mkdir(parents=True, exist_ok=True)

    def save(self, project: Dict[str, Any]) -> bool:
        """
        Save alignment project.

        Args:
            project: AlignmentProject dict

        Returns:
            True if successful
        """
        try:
            score_id = project.get("scoreId")
            if not score_id:
                logger.error("Project missing scoreId")
                return False

            file_path = self.data_dir / f"{score_id}.json"
            with open(file_path, 'w') as f:
                json.dump(project, f, indent=2)

            logger.info(f"Alignment saved: {file_path}")
            return True
        except Exception as e:
            logger.error(f"Save failed: {e}")
            return False

    def load(self, score_id: str) -> Optional[Dict[str, Any]]:
        """
        Load alignment project.

        Args:
            score_id: Score identifier

        Returns:
            Project dict or None
        """
        try:
            file_path = self.data_dir / f"{score_id}.json"
            if not file_path.exists():
                return None

            with open(file_path, 'r') as f:
                data = json.load(f)

            logger.info(f"Alignment loaded: {file_path}")
            return data
        except Exception as e:
            logger.error(f"Load failed: {e}")
            return None

    def list_projects(self) -> List[str]:
        """List all saved score IDs."""
        return [p.stem for p in self.data_dir.glob("*.json")]

    def delete(self, score_id: str) -> bool:
        """Delete alignment project."""
        try:
            file_path = self.data_dir / f"{score_id}.json"
            if file_path.exists():
                file_path.unlink()
                logger.info(f"Alignment deleted: {score_id}")
                return True
            return False
        except Exception as e:
            logger.error(f"Delete failed: {e}")
            return False