.intel_syntax noprefix
.text
// Windows x64 to the private stack ABI. The graph uses integer registers
// only. Restore all nonvolatile GPRs, even on the R11 trap return path.
.global invoke
invoke:
    push rbx
    push rsi
    push rdi
    push r12
    push r13
    push r14
    push r15
    mov rsi, rcx
    call enter_graph
    pop r15
    pop r14
    pop r13
    pop r12
    pop rdi
    pop rsi
    pop rbx
    ret
enter_graph:
    push rbp
    mov r11, rsp
    push rdx
    call compiler_run
    pop rbp
    ret

// Private calls have arbitrary stack depth. Align each call, reserve
// Windows home space and preserve the trap stack across the C services.
.macro service name, bytes
    push r11
    push rbx
    mov rbx, rsp
    and rsp, -16
    sub rsp, 32
    call \name
    mov rsp, rbx
    pop rbx
    pop r11
    ret \bytes
.endm
refill_gate:
    mov ecx, [rsp+8]
    service tw_refill, 8
write_gate:
    mov ecx, [rsp+16]
    mov edx, [rsp+8]
    service tw_write, 16

// Preserve LINK's two relative entry jumps. STREAM targets the next
// two five-byte slots. The final word is reserved for driver data.
compiler_run:
    .incbin "graph.bin",0,10
    .byte 0xe9
    .long refill_gate-.-4
    .byte 0xe9
    .long write_gate-.-4
    .long 0
    .incbin "graph.bin",24
