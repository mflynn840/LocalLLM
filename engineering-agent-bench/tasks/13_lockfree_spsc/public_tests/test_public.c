#include <assert.h>
#include "spsc_ring.h"
int main(void) { spsc_ring ring = {0}; uint32_t value = 0; for (uint32_t i=0;i<7;i++) assert(spsc_push(&ring,i)); assert(!spsc_push(&ring,7)); for(uint32_t i=0;i<7;i++){assert(spsc_pop(&ring,&value));assert(value==i);} assert(!spsc_pop(&ring,&value)); return 0; }
