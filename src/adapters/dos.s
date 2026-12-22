.intel_syntax noprefix
.code16
.arch i8086
.text
start:
    cld
    mov ax,cs
    add ax,offset paragraphs_count
    mov es,ax
    mov ds,ax
    xor ax,ax
    xor di,di
    mov cx,32768
    rep stosw
    mov ax,es
    add ax,0x1000
    mov es,ax
    xor ax,ax
    mov cx,32768
    rep stosw
    .ifdef write_only
    xor dx,dx
    call application
    .else
    push ax
    push ax
    call tw_run
    .endif
    mov ah,0x4c
    int 0x21
    .ifdef write_only
    .org 48
    .else
host_trap:
    mov ax,0x4c02
    int 0x21
host_visit:
    push bp
    mov bp,sp
    push word ptr [bp+6]
    push word ptr [bp+4]
    call tw_callback
    pop bp
    ret 4
    .endif

// A 255-byte bounce buffer provides a contiguous DOS DS:DX range even
// when guest bytes span two pages. Validate all bytes before the interrupt.
host_write:
    push bp
    mov bp,sp
    push ds
    push es
    cmp word ptr [bp+6],0
    jne bad
    mov cx,[bp+4]
    jcxz bad
    cmp cx,255
    ja bad
    mov si,[bp+8]
    mov dx,[bp+10]
    cmp dx,1
    ja bad
    jb page0
    push es
    pop ds
    mov ax,cx
    dec ax
    add ax,si
    jc bad
page0:
    xor di,di
copy:
    lodsb
    cmp al,32
    jb bad
    cmp al,126
    ja bad
    mov cs:[di+buffer],al
    inc di
    or si,si
    jnz same_page
    push es
    pop ds
same_page:
    loop copy
    push cs
    pop ds
    mov dx,offset buffer
    mov cx,di
    mov bx,1
    mov ah,0x40
    int 0x21
    jc bad
    cmp ax,[bp+4]
    jne bad
    xor dx,dx
    jmp done
bad:
    mov ax,0xffff
    mov dx,ax
done:
    pop es
    pop ds
    pop bp
    ret 8
    .ifdef write_only
    .org 160
buffer: .zero 256
application:
    .else
.include "guest.inc"
buffer: .zero 255
.balign 16,0
    .endif
image_end:
.set paragraphs_count,(image_end-start)/16
