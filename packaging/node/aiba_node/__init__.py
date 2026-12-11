"""Installable companion entry point; reuse the version-matched shared adapters."""
def main():
    from computer.companion import main as run
    return run()
