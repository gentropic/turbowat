.intel_syntax noprefix
.code16
.arch i8086
.text
image:
    .incbin "body.bin"

// SS holds six bytes per unit in plan order: low and high page
// segments, then a frame cursor in dwords. CS holds immutable gates.
// BP+8 is out, BP+4 is args. All guest addresses remain byte offsets.
.macro area src,dst,entry,output,total,srcmax,dstmax
    mov bx,offset meta\@
    jmp enter_area
meta\@:
    .word \src,\dst,\entry,\output,\total,\srcmax,\dstmax
.endm

// A direct call in a mixed graph still needs the provider's pages.
// Copy the physical argument words in their original stack order.
.macro direct dst,entry,bytes
    cmp word ptr ss:[\dst+4],0
    je 1f
    int3
1:  push bp
    mov bp,sp
    push ds
    push es
    mov ds,ss:[\dst]
    mov es,ss:[\dst+2]
.if \bytes
    mov si,\bytes
2:  push word ptr [bp+si+2]
    sub si,2
    jnz 2b
.endif
    call image+\entry
    pop es
    pop ds
    pop bp
    ret \bytes
.endm

bad_frame:
    int3
enter_area:
    push bp
    mov bp,sp
    push ds
    push es
    push bx
    mov si,cs:[bx]
    mov di,cs:[bx+2]
    push word ptr ss:[si+4]
    push word ptr ss:[di+4]

    // Convert aligned 17-bit offsets to dword indices without wrap.
    mov ax,[bp+8]
    mov dx,[bp+10]
    test al,3
    jnz bad_frame
    cmp dx,1
    ja bad_frame
    shr dx,1
    rcr ax,1
    shr ax,1
    cmp ax,[bp-8]
    jb bad_frame
    cmp ax,cs:[bx+10]
    ja bad_frame
    push ax
    mov dx,[bp-10]
    cmp dx,cs:[bx+12]
    ja bad_frame
    add ax,cs:[bx+8]
    add dx,cs:[bx+8]
    mov ss:[si+4],ax
    mov ss:[di+4],dx

    // Verify the contiguous input or the empty-input sentinel.
    xor ax,ax
    xor dx,dx
    mov cx,cs:[bx+6]
    cmp cx,cs:[bx+8]
    je 1f
    mov ax,[bp-12]
    add ax,cx
    call byte_offset
1:  cmp ax,[bp+4]
    jne bad_frame
    cmp dx,[bp+6]
    jne bad_frame

    // Clear the staged result, then copy the arguments by value.
    mov dx,[bp-10]
    mov ax,-1
    call transfer
    mov bx,[bp-6]
    mov ax,[bp-10]
    call byte_offset
    push dx
    push ax
    mov cx,cs:[bx+8]
    sub cx,cs:[bx+6]
    jz empty_input
    mov ax,[bp-12]
    add ax,cs:[bx+6]
    mov dx,[bp-10]
    add dx,cs:[bx+6]
    call transfer
    mov bx,[bp-6]
    mov ax,[bp-10]
    add ax,cs:[bx+6]
    call byte_offset
    jmp invoke
empty_input:
    xor ax,ax
    xor dx,dx
invoke:
    push dx
    push ax
    mov ds,ss:[di]
    mov es,ss:[di+2]
    call word ptr cs:[bx+4]
    mov bx,[bp-6]
    mov si,cs:[bx+2]
    mov di,cs:[bx]
    mov cx,ax
    or cx,dx
    jnz release
    mov ax,[bp-10]
    mov dx,[bp-12]
    mov cx,cs:[bx+6]
    call transfer
    xor ax,ax
    xor dx,dx
release:
    mov cx,[bp-10]
    mov ss:[si+4],cx
    mov cx,[bp-8]
    mov ss:[di+4],cx
    lea sp,[bp-4]
    pop es
    pop ds
    pop bp
    ret 8

byte_offset:
    xor dx,dx
    shl ax,1
    shl ax,1
    rcl dx,1
    ret

// SI and DI select unit descriptors. AX and DX are aligned dword
// indices, CX is a nonzero count. No dword straddles a page boundary.
// Re-select each segment from its owner, even for nonadjacent pages.
transfer:
    cld
again:
    push si
    push di
    mov bx,dx
    shl bx,1
    shl bx,1
    jnc 1f
    add di,2
1:  mov es,ss:[di]
    mov di,bx
    cmp ax,-1
    je zero
    mov bx,ax
    shl bx,1
    shl bx,1
    jnc 2f
    add si,2
2:  mov ds,ss:[si]
    mov si,bx
    movsw
    movsw
    inc ax
    jmp next
zero:
    mov word ptr es:[di],0
    mov word ptr es:[di+2],0
next:
    inc dx
    pop di
    pop si
    loop again
    ret
