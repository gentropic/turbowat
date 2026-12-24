.intel_syntax noprefix
.text
.global _start
_start:
    lea r15,[rsp+16]              # argv[1]
    # Keep the inherited SIGPIPE disposition for Unix pipelines.
    lea rsi,[rip+pages]
    call enter
    mov edi,eax
    shr rax,32
    jz exit
trapped:
    mov edi,253
exit:
    mov eax,60
    syscall
enter:
    push rbp
    mov r11,rsp
    push 0
    call guest_run
    pop rbp
    ret

host_read:
    xor edi,edi
    jmp transfer
host_write:
    mov edi,1
    jmp transfer
host_error:
    mov edi,2
    jmp transfer
host_arg:
    mov edi,3
transfer:
    # Input and output records live in the compiler's checked frame.
    mov ecx,[rsp+8]
    mov edx,[rsi+rcx+4]
    mov ecx,[rsi+rcx]
    mov eax,65536
    sub eax,ecx
    jc invalid
    cmp edx,eax
    ja invalid
    cmp edi,3
    je argument
    push r11
    push rsi
    lea rsi,[rsi+rcx+65536]
retry:
    xor eax,eax
    test edi,edi
    setne al
    syscall
    cmp eax,-4
    je retry
    pop rsi
    pop r11
    test eax,eax
    jns finish
    jmp failed
argument:
    mov rdi,[r15]
    test rdi,rdi
    jz failed
    xor eax,eax
scan:
    cmp byte ptr [rdi+rax],0
    je copy
    cmp eax,edx
    jae oversized
    inc eax
    jmp scan
copy:
    add r15,8
    push rsi
    lea rdx,[rsi+rcx+65536]
    mov rsi,rdi
    mov rdi,rdx
    mov ecx,eax
    rep movsb
    pop rsi
    jmp finish
oversized:
    mov eax,-2
    jmp finish
invalid:
    mov eax,-3
    jmp finish
failed:
    mov eax,-1
finish:
    mov ecx,[rsp+16]
    mov [rsi+rcx],eax
    xor eax,eax
    ret 16
.bss
.balign 16
pages: .zero 131072
.text
