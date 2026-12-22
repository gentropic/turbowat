.intel_syntax noprefix
.code16
.arch i8086
.text
// DX:AX input and output. These loops specialize indices for the test ranges.
.ifdef SUM
    mov cx,ax
    xor bx,bx
    xor ax,ax
    jcxz done
next:
    add ax,bx
    adc dx,0
    add ax,bx
    adc dx,0
    add ax,1
    adc dx,0
    inc bx
    loop next
done:
    ret
.endif
.ifdef CALLS
    mov cx,ax
    push ax
    xor bx,bx
    xor ax,ax
    jcxz done
next:
    call odd
    add ax,si
    adc dx,0
    inc bx
    loop next
done:
    pop bx
    sub ax,bx
    sbb dx,0
    ret
odd:
    mov si,bx
    shl si,1
    inc si
    ret
.endif
.ifdef SIEVE
    mov cx,ax
    mov bx,2
    xor ax,ax
    cmp cx,bx
    jbe done
clear:
    mov [bx+256],al
    inc bx
    cmp bx,cx
    jb clear
    mov bx,2
next:
    cmp byte ptr [bx+256],0
    jne skip
    inc ax
    mov si,bx
mark:
    add si,bx
    cmp si,cx
    jae skip
    mov byte ptr [si+256],1
    jmp mark
skip:
    inc bx
    cmp bx,cx
    jb next
done:
    ret
.endif
.ifdef SORT
    mov cx,ax
    xor bx,bx
    mov [bx+256],dl
fill:
    inc bx
    mov [bx+256],al
    dec ax
    jnz fill
    mov bx,1
next:
    inc bx
    cmp bx,cx
    ja checksum
    mov al,[bx+256]
    mov si,bx
shift:
    mov ah,[si+255]
    cmp ah,al
    jbe insert
    mov [si+256],ah
    dec si
    jmp shift
insert:
    mov [si+256],al
    jmp next
checksum:
    xor bx,bx
    xor si,si
addnext:
    inc bx
    mov al,[bx+256]
    mul bl
    add si,ax
    adc dx,0
    cmp bx,cx
    jb addnext
    mov ax,si
    ret
.endif
