/* Exercise the same decoder and value stack as a recovery build, without
 * adding a testing interface to the distributed C99 interpreter. */
#define main recovery_main
#include "recover.c"
#undef main

int main(int argc, char **argv) {
    need(argc==2 || argc==4);
    /* (param i32 i32) (result i32) local.get 0, local.get 1, op, end */
    Byte body[] = {0,32,0,32,1,(Byte)atoi(argv[1]),11};
    Module m = {.name=str("probe"), .imported=2};
    Func f = {.module=&m, .args=2};
    m.defs = &f;
    decode(&f,(Slice){body,sizeof body});
    if (argc==4) {
        capacity = 2;
        stack = malloc(capacity*sizeof *stack);
        need(stack);
        stack[0] = (U)strtoll(argv[2],NULL,10);
        stack[1] = (U)strtoll(argv[3],NULL,10);
        printf("%u\n",call(&f,0));
        free(stack);
    }
    free(f.code);
    return 0;
}
