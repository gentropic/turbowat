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

host_more:
    xor eax,eax
    cmp qword ptr [r15],0
    setne al
    jmp finish
host_close:
    mov ecx,[rsp+8]
    mov edi,[rsi+rcx]
    mov eax,3
    push r11
    syscall                       # Never retry close after EINTR.
    pop r11
    jmp finish
host_open:
    mov edi,4
    jmp transfer
host_readFile:
    mov edi,5
    jmp transfer
host_create:
    mov edi,6
    jmp transfer
host_putFile:
    mov edi,7
    jmp transfer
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
    xor r8d,r8d                   # O_RDONLY
    cmp edi,6
    je open_path
    cmp edi,4
    je open_path
    xor eax,eax
    cmp edi,5
    jb standard
    seta al                       # SYS_write for putFile
    mov edi,[rsp+8]
    mov edi,[rsi+rdi+8]
    jmp buffer
standard:
    test edi,edi
    setne al
buffer:
    push r11
    push rsi
    lea rsi,[rsi+rcx+65536]
    jmp transfer_syscall
open_path:
    cmp edx,eax
    jae invalid
    cmp edi,6
    jne open_flags
    mov edi,[rsp+8]
    mov r8d,[rsi+rdi+8]
    cmp r8d,1
    ja invalid
    shl r8d,9
    add r8d,0x241                 # create and truncate or append
open_flags:
    lea rdi,[rsi+rcx+65536]
    cmp byte ptr [rdi+rdx],0
    jne invalid
    push r11
    push rsi
    mov esi,r8d
    mov edx,438                   # 0666 subject to umask
    mov eax,2
transfer_syscall:
    mov r8d,eax
retry:
    mov eax,r8d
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
