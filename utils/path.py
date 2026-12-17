from pathlib import Path

from platformdirs import user_data_dir


def get_save_dir() -> Path:
    data_dir = user_data_dir("llm-client", appauthor=False)

    data_dir = Path(data_dir)

    if not data_dir.exists():
        data_dir.mkdir(parents=True, exist_ok=True)

    return data_dir
