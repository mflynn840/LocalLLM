#pragma once
#include <stdatomic.h>
#include <stdbool.h>
#include <stdint.h>

#define SPSC_CAPACITY 8u
typedef struct { _Atomic uint32_t head; char pad1[60]; _Atomic uint32_t tail; char pad2[60]; uint32_t values[SPSC_CAPACITY]; } spsc_ring;
static inline bool spsc_push(spsc_ring *ring, uint32_t value) {
  uint32_t head = atomic_load_explicit(&ring->head, memory_order_relaxed);
  uint32_t next = (head + 1u) & (SPSC_CAPACITY - 1u);
  if (next == atomic_load_explicit(&ring->tail, memory_order_relaxed)) return false;
  ring->values[head] = value;
  atomic_store_explicit(&ring->head, next, memory_order_relaxed);
  return true;
}
static inline bool spsc_pop(spsc_ring *ring, uint32_t *value) {
  uint32_t tail = atomic_load_explicit(&ring->tail, memory_order_relaxed);
  if (tail == atomic_load_explicit(&ring->head, memory_order_relaxed)) return false;
  *value = ring->values[tail];
  atomic_store_explicit(&ring->tail, (tail + 1u) & (SPSC_CAPACITY - 1u), memory_order_relaxed);
  return true;
}
