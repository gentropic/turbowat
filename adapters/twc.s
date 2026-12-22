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
    call frontend
    or dx,dx
    jz send
    neg ax
    mov ah,0x4c
    int 0x21
send:
    push es
    pop ds
    mov si,ax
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
    mov ax,0x4c00
    int 0x21
io_failed:
    mov ax,0x4cff
    int 0x21
frontend:
    .incbin "module86c.bin"
    .balign 16,0
    .set pages,(.-start)/16
