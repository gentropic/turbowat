.intel_syntax noprefix
.code16
.arch i8086
.text
// 16-bit DOS filter. Redirect both handles to ordinary files.
start:
    cld
    mov ax,cs
    add ax,offset pages
    mov ds,ax
    mov es,ax
    xor ax,ax
    xor di,di
    mov cx,32768
    rep stosw
    mov ax,ds
    add ax,0x1000
    mov es,ax
    xor ax,ax
    mov cx,32768
    rep stosw
    .ifdef result_mode
    xor dx,dx
    jmp compile_args
    .else
    .ifdef refill_size
    // E16: ordinary redirected file, length in DX:AX. Rewind before entry.
    mov word ptr [0],refill_base
    mov word ptr [refill_cap],refill_size
    xor bx,bx
    xor cx,cx
    xor dx,dx
    mov ax,0x4202
    int 0x21
    jnc have_length
    jmp io_failed
have_length:
    push dx
    push ax
    xor cx,cx
    xor dx,dx
    mov ax,0x4200
    int 0x21
    pop ax
    pop dx
    jnc length_ready
    jmp io_failed
length_ready:
    mov word ptr [6],1
    mov word ptr [8],65535
    .else
    mov word ptr [0],4096
    mov word ptr [6],1
    mov word ptr [8],65535
    mov dx,4096
read_more:
    xor bx,bx
    xor cx,cx
    sub cx,dx
    cmp cx,8192
    jbe read_chunk
    mov cx,8192
read_chunk:
    mov ah,0x3f
    int 0x21
    jc io_failed
    or ax,ax
    jz compile
    add dx,ax
    jnc read_more
    mov ax,0x4cfe
    int 0x21
compile:
    mov ax,dx
    sub ax,4096
    xor dx,dx
    .endif
    .endif
compile_args:
    .ifdef segmented
    push dx
    push ax
    .byte 0x9a
entry_pointer:
    .word 0,0
    .else
    .ifdef bench
    // Sample the guest BIOS clock only around the original raw image.
    push ax
    xor ah,ah
    int 0x1a
    mov cs:[ticks],dx
    mov cs:[ticks+2],cx
    pop ax
    xor dx,dx
    .endif
    call frontend
    .ifdef bench
    push dx
    push ax
    xor ah,ah
    int 0x1a
    mov cs:[ticks+4],dx
    mov cs:[ticks+6],cx
    pop ax
    pop dx
    .endif
    .endif
    .ifdef result_mode
    // Return a four-byte result through redirected standard output.
    mov [0],ax
    mov [2],dx
    mov si,4
    jmp write_init
    .else
    or dx,dx
    jz send
    neg ax
    mov ah,0x4c
    int 0x21
send:
    push es
    pop ds
    mov si,ax
    .endif
write_init:
    xor dx,dx
write_more:
    mov cx,si
    cmp cx,8192
    jbe write_chunk
    mov cx,8192
write_chunk:
    mov bx,1
    mov ah,0x40
    int 0x21
    jc io_failed
    or ax,ax
    jz io_failed
    add dx,ax
    sub si,ax
    jnz write_more
    .ifdef bench
    push cs
    pop ds
    mov dx,offset clock_name
    xor cx,cx
    mov ah,0x3c
    int 0x21
    jc io_failed
    mov bx,ax
    mov dx,offset ticks
    mov cx,8
    mov ah,0x40
    int 0x21
    jc io_failed
    cmp ax,8
    jne io_failed
    mov ah,0x3e
    int 0x21
    jc io_failed
    .endif
    mov ax,0x4c00
    int 0x21
io_failed:
    mov ax,0x4cff
    int 0x21
    .ifdef bench
clock_name: .asciz "CLOCK.BIN"
ticks: .space 8
    .endif
    .ifndef segmented
frontend:
    .ifdef command_tail
    // E12 MZ entry CS is the load segment, 16 paragraphs after the PSP.
    // Copy the command tail into temporary workspace before running the filter.
    push ax
    push es
    push ds
    push ds
    pop es
    mov ax,cs
    sub ax,16
    mov ds,ax
    mov si,0x80
    mov di,36
    mov cx,64
    rep movsw
    pop ds
    pop es
    pop ax
    mov word ptr [14],0x4f54
    .endif
    .ifdef refill_size
    // Replace only function zero's three-byte PUSH BP / MOV BP,SP
    // with a near jump. All image-relative displacements stay unchanged.
    .incbin "module86c.bin",0,6
    .byte 0xe9
    .word refill - . - 2
    .incbin "module86c.bin",9
refill:
    push bp
    mov bp,sp
    mov cx,[bp+4]
    mov dx,[0]
    xor bx,bx
    mov ah,0x3f
    int 0x21
    jc refill_error
    xor dx,dx
    jmp refill_return
refill_error:
    mov ax,-1
    cwd
refill_return:
    pop bp
    ret 4
    .else
    .incbin "module86c.bin"
    .endif
    .balign 16,0
    .set pages,(.-start)/16
    .else
    .balign 16,0
    .endif
