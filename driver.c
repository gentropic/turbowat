// Trusted local fixtures only. One process per invocation, binary stdin/out.
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
extern uint64_t tw_run(uint32_t arg, unsigned char *memory);
static unsigned char mem[131072];
int main(int argc, char **argv) {
    if(argc!=2 || fread(mem,1,sizeof mem,stdin)!=sizeof mem) return 2;
    uint64_t r=tw_run((uint32_t)strtoul(argv[1],NULL,10),mem);
    if(fwrite(&r,1,8,stdout)!=8 || fwrite(mem,1,sizeof mem,stdout)!=sizeof mem) return 3;
    return 0;
}
