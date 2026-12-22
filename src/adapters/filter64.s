.intel_syntax noprefix
.text
.global _start
# E24 Linux x86-64. pack64.tw appends one trusted E23 filter at image.
.set ram, 0x420000
.set input, ram+4096
.set output, ram+65536
_start:
    mov esi,ram
    mov dword ptr [rsi],4096
    mov dword ptr [rsi+4],65536
    mov dword ptr [rsi+8],65536
    mov esi,input
    mov edx,61441                 # one extra byte detects overflow at exact capacity
    xor edi,edi
read_more:
    xor eax,eax                   # read(0, position, remaining)
    syscall
    cmp eax,-4                    # EINTR
    je read_more
    test eax,eax
    js io_error
    jz ready
    add esi,eax
    sub edx,eax
    jnz read_more
    mov edi,254
    jmp exit
ready:
    lea edi,[rsi-input]
    mov esi,ram
    call image
    mov edi,253
    mov edx,eax
    shr rax,32                    # trap sentinel 2^32
    jnz exit
    test edx,edx
    js failed
    cmp edx,65536
    ja exit
    mov esi,output
    mov edi,1
    jmp check
write_more:
    mov eax,1                     # write(1, position, remaining)
    syscall
    cmp eax,-4
    je write_more
    test eax,eax
    jle io_error
    add esi,eax
    sub edx,eax
check:
    test edx,edx
    jnz write_more
    xor edi,edi
    jmp exit
failed:
    neg edx
    cmp edx,252
    cmovbe edi,edx
    jmp exit
io_error:
    mov edi,255
exit:
    mov eax,60
    syscall
    .balign 4,0x90
image:
