from multiprocessing import freeze_support


def main():
    from .app import App

    App().mainloop()


if __name__ == "__main__":
    freeze_support()
    main()
