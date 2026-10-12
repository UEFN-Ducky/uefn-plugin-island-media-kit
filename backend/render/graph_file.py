"""FFmpeg 9 file-backed option keeps graphs outside the Windows command line."""
import os
from contextlib import contextmanager
import tempfile
from pathlib import Path

def write_graph(graph, folder):
    """Return a closed UTF-8 file FFmpeg can open on Windows."""
    fd, name = tempfile.mkstemp(prefix="imk-filter-",suffix=".txt",dir=folder)
    path=Path(name)
    try:
        with os.fdopen(fd,"w",encoding="utf-8",newline="") as stream:
            stream.write(graph)
    except BaseException:
        path.unlink(missing_ok=True)
        raise
    return path

@contextmanager
def managed_graph(graph, folder):
    """Keep the closed graph file until the consumer exits, including exceptions."""
    path = write_graph(graph, folder)
    try:
        yield path
    finally:
        path.unlink(missing_ok=True)


def graph_arguments(path):
    return ["-/filter_complex",str(path)]
