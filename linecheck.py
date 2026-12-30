"""Keep the evaluator out of the spawned radio and hub workers."""

if __name__ == "__main__":
    from interference.study import main

    main()
