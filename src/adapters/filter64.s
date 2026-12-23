.intel_syntax noprefix
.text
.global _start
# E24 Linux x86-64. pack64.tw appends one trusted E23 filter at image.
.set ram, 0x420000
.ifdef objects
.set input, ram+2656
.else
.set input, ram+4096
.endif
.set output, ram+65536
_start:
    .ifdef large
    .include "large46.inc"
    .else
    mov esi,ram
    mov dword ptr [rsi],input-ram
    mov dword ptr [rsi+4],65536
    mov dword ptr [rsi+8],65536
    .ifdef objects
    xor edi,edi
    .else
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
    .endif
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
    .endif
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
    .ifdef objects
# AWL only. R15 holds the current object. Preserve R11 (trap stack)
# and RSI (guest memory base) across the Linux system calls.
refill:
    mov edx,[rsp+8]
    push rsi
    push r11
    .ifdef large
    cmp edx,-3
    je append_block
    cmp edx,-4
    je patch_word
    .endif
    .ifdef incremental
    cmp edx,-3
    je open_file
    cmp edx,-4
    je close_cache
    cmp edx,-5
    jne 1f
    mov edi,[input+260]
    mov esi,ram+256
    mov edx,256
    jmp read_bytes
close_cache:
    mov edi,[input+260]
    jmp close_handle
1:
    .endif
    cmp edx,-1
    je list_byte
    cmp edx,-2
    je close_file
    test edx,edx
    jz open_file
    mov edi,r15d
    mov esi,input
    jmp read_bytes
list_byte:
    xor edi,edi
    mov esi,input+256
    mov edx,1
read_bytes:
    xor eax,eax
    syscall
    cmp eax,-4
    je read_bytes
    test eax,eax
    js io_error
    test edi,edi
    jnz return_value
    dec eax
    js return_value
    movzx eax,byte ptr [rsi]
    jmp return_value
open_file:
    mov eax,2
    mov edi,input
    mov esi,0x20800                 # O_NOFOLLOW | O_NONBLOCK, read only
    syscall
    test eax,eax
    .ifdef incremental
    cmp eax,-2                    # ENOENT is a cache miss
    je return_value
    test eax,eax
    js io_error
    cmp edx,-3
    jne 1f
    mov [input+260],eax
    xor eax,eax
    jmp return_value
1:
    .else
    js io_error
    .endif
    mov r15d,eax
    xor eax,eax
    jmp return_value
close_file:
    mov edi,r15d
close_handle:
    mov eax,3
    syscall
return_value:
    pop r11
    pop rsi
    ret 8
    .endif
    .balign 4,0x90
image:
    .ifdef objects
    # Displacement for the five-byte JMP replacing refill's prologue.
    .long refill-(image+12+5)
    .endif
