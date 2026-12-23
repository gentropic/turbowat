"""E63. Stage the typed view compiler with both E62 name stores."""
from build import ROOT
from build62 import build as records


def build(folder):
    return records(folder, 'types63')


if __name__ == '__main__':
    for name,(raw,bounds,capacity) in build(ROOT/'build/e63').items():
        print(name, len(raw), bounds, capacity)
