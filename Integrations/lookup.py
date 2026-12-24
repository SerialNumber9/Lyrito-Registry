"""Use the installed SDK for exact version lookups, including legacy calls."""
from registry.sdk import lookup as sdk_lookup
from registry.sdk.__main__ import main


def lookup(requests, snapshot, state):
    return sdk_lookup(requests, snapshot=snapshot, state=state)


if __name__ == "__main__":
    main()
