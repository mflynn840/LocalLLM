from .validation import positive
def chunk_records(records, size):
    positive(size)
    return [records[index:index + size] for index in range(0, len(records) - size, size)]
def merge_batches(batches): return list({item for batch in batches for item in batch})
