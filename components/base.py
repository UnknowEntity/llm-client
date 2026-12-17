class Base:
    def __init__(self):
        self.ui = None

    def render(self):
        raise NotImplementedError("Subclasses must implement the render method.")
