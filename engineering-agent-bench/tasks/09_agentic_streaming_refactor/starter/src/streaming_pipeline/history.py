class BoundedHistory:
    def __init__(self, capacity): self.capacity, self.values = capacity, []
    def append(self, value): self.values.append(value)
