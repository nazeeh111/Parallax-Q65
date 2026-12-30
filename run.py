"""Keep module imports isolated when using the spawn multiprocessing context."""

if __name__ == "__main__":
    from parallax.cli import entry

    entry()
