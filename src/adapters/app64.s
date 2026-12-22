.intel_syntax noprefix
.text
.global _start
# Linux x86-64. A zero-filled 128 KiB PT_LOAD begins at 0x420000.
_start:
    # Ignore SIGPIPE so a closed output pipe returns a write error.
    xor eax,eax
    push rax
    push rax
    push rax
    push 1
    mov rsi,rsp
    mov edi,13
    xor edx,edx
    mov r10d,8
    mov al,13                       # rt_sigaction
    syscall
    add rsp,32
    test eax,eax
    jnz trap
    .ifdef arguments
    lea r15,[rsp+16]                # first argument after argv[0]
    .endif
    xor edi,edi
    mov esi,0x420000
    call image
    mov edi,eax
    shr rax,32                      # E23 trap sentinel
    jz exit
trap:
    mov edi,253
exit:
    mov eax,60
    syscall

    .org 80,0x90
host_read:
    xor edi,edi
    jmp service
    .ifdef arguments
    .org 84,0x90
    jmp host_arg
    .endif
    .org 88,0x90
host_write:
    mov edi,1
service:
    # The guest pushes p, then n in eight-byte slots. Validate both
    # before touching memory or consuming input. RSI and R11 are live.
    mov edx,[rsp+8]
    lea eax,[rdx-1]
    cmp eax,254
    ja invalid
    mov eax,131072
    sub eax,edx
    mov ecx,[rsp+16]
    cmp ecx,eax
    ja invalid
    push r11
    push rsi
    add rsi,rcx
    test edi,edi
    jz transfer
    mov ecx,edx
validate:
    mov al,[rsi+rcx-1]
    sub al,32
    cmp al,94
    ja failed
    loop validate
transfer:
    mov eax,edi                     # read(0,...) or write(1,...)
    syscall
    cmp eax,-4                      # EINTR
    je transfer
    test eax,eax
    js failed
    test edi,edi
    jz done                         # short read or EOF is valid
    cmp eax,edx
    je done
failed:
    or eax,-1
done:
    pop rsi
    pop r11
    ret 16
invalid:
    or eax,-1
    ret 16
    .ifdef arguments
# R15 holds the argument cursor outside guest memory. Probe through
# the capacity byte so a full buffer succeeds without copying a NUL.
host_arg:
    mov eax,-3
    mov edx,[rsp+8]
    lea ecx,[rdx-1]
    cmp ecx,254
    ja arg_done
    mov edi,131072
    sub edi,edx
    mov ecx,[rsp+16]
    cmp ecx,edi
    ja arg_done
    mov r8,[r15]
    mov eax,-1
    test r8,r8
    jz arg_done
    xor eax,eax
arg_length:
    cmp byte ptr [r8+rax],0
    je arg_copy
    inc eax
    cmp eax,edx
    jbe arg_length
    mov eax,-2
    jmp arg_done
arg_copy:
    lea rdi,[rsi+rcx]
    mov ecx,eax
    push rsi
    mov rsi,r8
    rep movsb
    pop rsi
    add r15,8
arg_done:
    ret 16
    .org 320,0x90
    .else
    .org 208,0x90
    .endif
image:
