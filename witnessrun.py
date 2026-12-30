"""Only the parent process loads the recorded test conditions."""

if __name__ == "__main__":
    from analysis.witness import main

    main()
