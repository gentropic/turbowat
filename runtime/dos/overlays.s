// E61. SI points at a resident (file offset, length) pair. The gate
// discards its own return IP before calling a callee that pops arguments.
// On return the gate reloads the caller without disturbing DX:AX or BP.
image61: .word 0
load61:
    pop di
    jnc resume61
    pop bx
    lea bx,[di+2]
    push bx
resume61:
    push di
    push ax
    push dx
    push ds
    push cs
    pop ds
    mov bx,[image61]
    mov dx,[si]
    .ifdef extended_offsets
    mov cx,[si+4]
    .else
    xor cx,cx
    .endif
    mov ax,0x4200
    int 0x21
    jc error61
    mov cx,[si+2]
    mov dx,offset raw+resident
    call read61
    jc error61
    pop ds
    pop dx
    pop ax
    pop di
    jmp word ptr cs:[di]
error61:
    pop ds
    jmp failed

// Read exactly CX bytes, including when DOS supplies short reads.
read61:
    mov ah,0x3f
    int 0x21
    jc 1f
    or ax,ax
    jz 1f
    add dx,ax
    sub cx,ax
    jnz read61
    ret
1:
    stc
    ret

.include "gates.s"
