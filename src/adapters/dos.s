.intel_syntax noprefix
.code16
.arch i8086
.text
    .ifdef interactive
    .set write_only,1
    .endif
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
    .ifdef arguments
    .org 46
cursor: .word 0x81
    .endif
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
.ifdef segmented
.set extra,2
.else
.set extra,0
.endif
host_write:
    push bp
    mov bp,sp
    push ds
    push es
    cmp word ptr [bp+6+extra],0
    jne bad
    mov cx,[bp+4+extra]
    jcxz bad
    cmp cx,255
    ja bad
    mov si,[bp+8+extra]
    mov dx,[bp+10+extra]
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
    cmp ax,[bp+4+extra]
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
    .ifdef segmented
    retf 8
    .else
    ret 8
    .endif
    .ifdef write_only
    .org 160
    .ifdef interactive
// Validate the entire destination before consuming stdin. DOS sees a
// contiguous buffer even when the Wasm destination straddles two pages.
host_read:
    push bp
    mov bp,sp
    push ds
    push es
    cmp word ptr [bp+6+extra],0
    jne bad
    mov cx,[bp+4+extra]
    dec cx
    cmp cx,254
    ja bad
    mov di,[bp+8+extra]
    mov dx,[bp+10+extra]
    cmp dx,1
    ja bad
    jb valid
    mov ax,cx
    add ax,di
    jc bad
valid:
    inc cx
    push cs
    pop ds
    mov dx,offset buffer
    xor bx,bx
    mov ah,0x3f
    int 0x21
    jc bad
    cmp ax,[bp+4+extra]
    ja bad
    mov cx,ax
    xor dx,dx
    jcxz done
copy_input:
    mov si,offset buffer
    mov di,[bp+8+extra]
    cmp word ptr [bp+10+extra],0
    jne scatter
    mov es,[bp-2]
scatter:
    movsb
    or di,di
    jnz next
    mov es,[bp-4]
next:
    loop scatter
    jmp done
    .org 256
    .ifdef arguments
// Keep the cursor in the adapter. DOS loads the PSP just below CS.
// Stage a whole token before committing a copy or advancing the cursor.
host_arg:
    push bp
    mov bp,sp
    push ds
    push es
    mov ax,-3
    cmp word ptr [bp+6+extra],0
    jne arg_exit
    mov cx,[bp+4+extra]
    dec cx
    cmp cx,254
    ja arg_exit
    cmp word ptr [bp+10+extra],1
    ja arg_exit
    jb arg_valid
    add cx,[bp+8+extra]
    jc arg_exit
arg_valid:
    mov bx,cs
    sub bx,16
    mov ds,bx
    xor bx,bx
    mov bl,[0x80]
    cmp bl,127
    ja arg_exit
    add bx,0x81
    mov si,cs:[cursor]
    push cs
    pop es
    mov di,offset buffer
    xor dx,dx
skip:
    mov ax,-1
    cmp si,bx
    jae arg_exit
    lodsb
    cmp al,32
    je skip
    cmp al,9
    je skip
    jmp token
arg_exit:
    cwd
    jmp done
more:
    cmp si,bx
    jae finish
    lodsb
token:
    cmp al,34
    jne literal
    xor dl,1
    jmp more
literal:
    test dl,dl
    jnz append
    cmp al,32
    je finish
    cmp al,9
    je finish
append:
    stosb
    jmp more
finish:
    mov ax,-3
    test dl,dl
    jnz arg_exit
    sub di,offset buffer
    inc ax
    cmp di,[bp+4+extra]
    ja arg_exit
    mov cs:[cursor],si
    mov ax,di
    mov cx,ax
    jcxz arg_exit
    push cs
    pop ds
    mov es,[bp-4]
    jmp copy_input
    .org 448
    .endif
    .endif
buffer: .zero 256
application:
    .else
.include "guest.inc"
buffer: .zero 255
.balign 16,0
    .endif
image_end:
.set paragraphs_count,(image_end-start)/16
