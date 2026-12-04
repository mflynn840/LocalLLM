---
noteId: "f6fe3db2ed3611f18cc4bf548aaf502a"
tags: []

---

Implement `lru.py` with `LRUCache(capacity)` using a hash map and doubly linked list, without `functools.lru_cache` or `collections.OrderedDict`. Support `get(key)` (return None if missing), `put(key, value)`, `delete(key)` (return True if present, otherwise False), `resize(capacity)`, and `clear()`. Capacity is a nonnegative integer; negative capacities must raise ValueError. Reads and updates make an entry most recently used. Capacity zero stores nothing. Get, put and delete must be O(1) average; resizing may take O(k) for k evictions. Include type annotations, documentation, and at least 20 independent unit tests including randomized comparison to a reference. Run your tests and report results.
