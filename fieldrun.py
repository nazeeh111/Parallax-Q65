"""Keep evaluation modules out of spawned workers."""

if __name__ == "__main__":
    from field.validate import main

    main()
