import multiprocessing
import sys

if __name__ == "__main__":  # the processes of the fantasy command load this file again: they must not run it
    multiprocessing.freeze_support()
    from flkm import cli

    sys.exit(cli.main())
