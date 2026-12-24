.intel_syntax noprefix
.code16
.arch i8086
.text
start:
    cld
    mov ax,ss
    sub ax,8192                  # Two pages immediately below the stack
    mov ds,ax
    mov es,ax
    xor ax,ax
    xor di,di
    mov cx,32768
    rep stosw
    mov ax,ds
    add ax,4096
    mov es,ax
    xor ax,ax
    mov cx,32768
    rep stosw
    xor dx,dx
    call image
    mov ah,0x4c
    int 0x21

host_read:
    xor bx,bx
    jmp transfer
host_write:
    mov bx,1
    jmp transfer
host_error:
    mov bx,2
    jmp transfer
host_arg:
    mov bx,3
transfer:
    push bp
    mov bp,sp
    push ds
    push es
    mov si,[bp+4]
    mov dx,[si]
    mov cx,[si+4]
    # Allow exactly 65536 bytes for an argument, with offset zero.
    mov ax,[si+2]
    or ax,[si+6]
    jnz wide
    mov ax,dx
    add ax,cx
    jnc valid
    jz valid
invalid:
    mov ax,-3
    jmp finish
wide:
    cmp bx,3
    jne invalid
    cmp word ptr [si+6],1
    jne invalid
    mov ax,[si+2]
    or ax,dx
    or ax,cx
    jnz invalid
    dec cx
valid:
    cmp bx,3
    je argument
    jcxz invalid
    push es
    pop ds
    mov ah,0x3f
    or bx,bx
    jz transfer_dos
    inc ah
transfer_dos:
    int 0x21
    jc failed
    xor dx,dx
    jmp result
failed:
    mov ax,-1
finish:
    cwd
result:
    pop es
    pop ds
    mov di,[bp+8]
    mov [di],ax
    mov [di+2],dx
    xor ax,ax
    xor dx,dx
    pop bp
    ret 8

# The PSP lives below the image. Scan into bounded staging storage so
# a malformed or oversized token never commits a partial argument.
argument:
    mov ax,cs
    sub ax,16
    mov ds,ax
    xor bx,bx
    mov bl,[0x80]
    cmp bl,127
    ja invalid
    add bx,0x81
    mov si,cs:[cursor]
    push cs
    pop es
    mov di,offset token
    xor dx,dx
skip:
    cmp si,bx
    jae failed
    lodsb
    cmp al,32
    je skip
    cmp al,9
    je skip
    jmp byte_in
more:
    cmp si,bx
    jae scanned
    lodsb
byte_in:
    cmp al,34
    jne literal
    xor dl,1
    jmp more
literal:
    test dl,dl
    jnz append
    cmp al,32
    je scanned
    cmp al,9
    je scanned
append:
    stosb
    jmp more
scanned:
    test dl,dl
    jz balanced
    jmp invalid
balanced:
    sub di,offset token
    mov ax,-2
    cmp di,cx
    jbe copy
    jmp finish
copy:
    mov cs:[cursor],si
    mov cx,di
    mov ax,cx
    mov es,[bp-4]
    mov ds,[bp-2]
    mov si,[bp+4]
    mov di,[si]
    push cs
    pop ds
    mov si,offset token
    rep movsb
    jmp finish
cursor: .word 0x81
token: .zero 127
image:
