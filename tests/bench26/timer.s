.intel_syntax noprefix
.code16
.arch i8086
.text
// DOS COM on a 640 KiB PC. Reserve two disjoint pages beyond CS.
    mov ax,cs
    add ax,0x1000
    mov ds,ax
    add ax,0x1000
    mov es,ax
.ifdef slice53
    // Seed the two bytes before the page boundary and the rest in ES.
    // The timed kernel only reads these bytes.
    mov word ptr ds:[65534],0x0100
    xor bx,bx
    mov al,2
fill53:
    mov es:[bx],al
    inc al
    inc bx
    cmp bx,input-2
    jb fill53
.endif
    mov word ptr cs:[iterations],1
    mov word ptr cs:[cursor],offset pilot
again:
    xor ah,ah
    int 0x1a
    mov cs:[start],dx
    mov ax,cs:[iterations]
    mov cs:[remaining],ax
more:
    mov ax,input
    xor dx,dx
    call kernel+entry
    cmp ax,expected & 65535
    jne failed
    cmp dx,expected >> 16
    jne failed
    dec word ptr cs:[remaining]
    jnz more
    xor ah,ah
    int 0x1a
    sub dx,cs:[start]
    mov bx,cs:[cursor]
    cmp bx,offset pilot
    jne save
    cmp dx,32
    jae save
    shl word ptr cs:[iterations],1
    jc failed
    jmp again
save:
    mov cs:[bx],dx
    add bx,2
    mov cs:[cursor],bx
    cmp bx,offset end
    jb again
    push cs
    pop ds
    mov dx,offset iterations
    mov cx,offset record_bytes
    mov bx,1
    mov ah,0x40
    int 0x21
    jc failed
    cmp ax,offset record_bytes
    jne failed
    mov ax,0x4c00
    int 0x21
failed:
    mov ax,0x4c01
    int 0x21
.balign 2
start: .word 0
remaining: .word 0
cursor: .word 0
iterations: .word 0
pilot: .word 0
samples: .space 6
end:
.set record_bytes,end-iterations
kernel:
