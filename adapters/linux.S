.intel_syntax noprefix
.text
.globl main
main:
    push rbp
    lea rsi, [rip+guest]
    push 0
    call tw_run
    pop rbp
    ret
host_trap:
    mov edi,2
    mov eax,60
    syscall
    ud2

// Preserve the private guest memory register across arbitrary SysV calls.
// Round down the private stack pointer before crossing the public boundary.
host_visit:
    push rbp
    mov rbp,rsp
    push rsi
    mov edi,[rbp+16]
    lea rsi,[rip+native_callback]
    and rsp,-16
    call c_visit
    mov rsi,[rbp-8]
    leave
    ret 8
native_callback:
    lea rsi,[rip+guest]
    push rdi
    call tw_callback
    ret
host_write:
    push rbp
    mov rbp,rsp
    push rsi
    mov rdi,rsi
    mov esi,[rbp+24]
    mov edx,[rbp+16]
    and rsp,-16
    call c_write
    mov rsi,[rbp-8]
    leave
    ret 16
.include "guest.inc"
.bss
.balign 16
guest: .zero 131072
.section .note.GNU-stack,"",@progbits
