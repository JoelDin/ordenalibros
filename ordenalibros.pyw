"""Abre OrdenaLibros. Sirve con doble clic o con: python3 ordenalibros.pyw"""
from multiprocessing import freeze_support

if __name__ == "__main__":
    freeze_support()
    from ordenalibros.__main__ import main

    main()
