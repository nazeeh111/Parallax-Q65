"""Avoid importing the evaluator in isolated station and packet processes."""

if __name__ == "__main__":
    from resilience.study import main

    main()
