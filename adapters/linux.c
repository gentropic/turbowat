#include <stdint.h>
#include <unistd.h>
uint32_t c_visit(uint32_t value, uint32_t (*callback)(uint32_t)) {
    return callback(value);
}
uint32_t c_write(const unsigned char *mem,uint32_t p,uint32_t n) {
    if (!n || n>255 || p>131072-n) return UINT32_MAX;
    for(uint32_t i=0;i<n;i++) if(mem[p+i]<32 || mem[p+i]>126) return UINT32_MAX;
    return write(1,mem+p,n)==(ssize_t)n?n:UINT32_MAX;
}
