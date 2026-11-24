"""Independent local working copies; no business rows or GUI dependencies."""
from .store import DraftStore,DraftError,draft_path,owner_key,validate_file,mark_recheck
