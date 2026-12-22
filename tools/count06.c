// Dynamic instruction counts on trusted E06 fixtures. No timing model.
#include <unicorn/unicorn.h>
#include <assert.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <inttypes.h>
#ifdef NDEBUG
#error Enable assertions
#endif
#define UC(expr) do { uc_err r=(expr); if(r!=UC_ERR_OK){fprintf(stderr,"%s\n",uc_strerror(r));return 1;} } while(0)
static unsigned char code[65536],data[65536],expected[65536],output[65536];
static uint64_t count,size_sum,calls;
static void observe(uc_engine *u,uint64_t address,uint32_t size,void *opaque) {
    (void)u; (void)opaque;
    count++; size_sum+=size;
    if (code[address-65536]==0xe8) calls++;
}
static size_t read_file(const char *file,unsigned char *buf,size_t cap) {
    FILE *f=fopen(file,"rb");
    assert(f);
    size_t n=fread(buf,1,cap,f);
    assert(n && !ferror(f) && fgetc(f)==EOF);
    fclose(f);return n;
}
int main(void) {
    const char *names[]={"tests/fixtures/module86.bin","tests/fixtures/module86c.bin","tests/fixtures/module86d.bin"};
    size_t n=read_file("src/frontend/module.tw",data+4096,65536-4096);
    size_t want=read_file("bootstrap/module.wasm",expected,65536);
    data[1]=16; data[6]=data[10]=1;
    for(int i=0;i<3;i++) {
        size_t len=read_file(names[i],code,65536);
        uc_engine *u;
        UC(uc_open(UC_ARCH_X86,UC_MODE_16,&u));
        for(int page=1;page<=7;page++) if(page==1||page==2||page==4||page==7)
            UC(uc_mem_map(u,page*65536,65536,UC_PROT_ALL));
        UC(uc_mem_write(u,65536,code,len));
        UC(uc_mem_write(u,4*65536,data,sizeof data));
        UC(uc_mem_write(u,0x2fffc,"\x00\xf0",2));
        int regs[]={UC_X86_REG_CS,UC_X86_REG_SS,UC_X86_REG_SP,UC_X86_REG_DS,UC_X86_REG_ES,UC_X86_REG_AX};
        uint16_t vals[]={0x1000,0x2000,0xfffc,0x4000,0x7000,(uint16_t)n};
        for(int j=0;j<6;j++) UC(uc_reg_write(u,regs[j],vals+j));
        uc_hook hook;
        count=size_sum=calls=0;
        UC(uc_hook_add(u,&hook,UC_HOOK_CODE,(void *)observe,NULL,65536,131071));
        UC(uc_emu_start(u,65536,0x1f000,0,80000000));
        uint16_t ax,dx,ip;
        UC(uc_reg_read(u,UC_X86_REG_AX,&ax));
        UC(uc_reg_read(u,UC_X86_REG_DX,&dx));
        UC(uc_reg_read(u,UC_X86_REG_IP,&ip));
        UC(uc_mem_read(u,7*65536,output,want));
        assert(ip==0xf000 && ax==want && dx==0 && !memcmp(output,expected,want));
        printf("%s raw=%zu instructions=%"PRIu64" executed_byte_sum=%"PRIu64" near_calls=%"PRIu64" output=%zu\n",
               names[i],len,count,size_sum,calls,want);
        fflush(stdout);
        UC(uc_close(u));
    }
}
