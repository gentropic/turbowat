// E62. Negative write addresses access name bytes. Value -1 reads.
// Local names stay resident. The global pool starts at logical byte 1312.
.set sent62,handle+22
record62:
    neg bx
    cmp bx,1
    je prefix62
    cmp bx,32
    jb failed_write
    cmp bx,2864
    ja failed_write
    jb in_range62
    // The eager last comparison in find may probe one byte past a name.
    // Return zero at the end of the pool without touching input history.
    cmp word ptr [bp+4],-1
    je accepted
    jmp failed_write
in_range62:
    .ifdef paged
    cmp bx,1312
    jb direct62
    sub bx,1312
    mov ax,bx
    and ax,0xff80
    and bx,127
    add bx,1312
    cmp ax,[page62]
    je direct62
    call switch62
    .endif
direct62:
    mov ax,[bp+4]
    cmp ax,-1
    je get62
    mov [bx],al
    .ifdef paged
    cmp bx,1312
    jb accepted
    mov byte ptr [dirty62],1
    .endif
    jmp accepted
get62:
    xor ax,ax
    mov al,[bx]
    cwd
    pop bp
    ret 8

// Drain import and export chunks before the prefix reaches live data.
prefix62:
    mov cx,[bp+4]
    cmp cx,1280
    ja failed_write
    add [sent62],cx
    mov dx,outbase
    mov bx,1
    call send
    jmp accepted

.ifdef paged
.set page62,handle+24
.set dirty62,handle+26
init62:
    // The workspace is zeroed. Reserve 13 complete pages before bodies.
    mov bx,[handle]
    mov si,13
1:
    mov dx,1312
    mov cx,128
    call send
    dec si
    jnz 1b
    ret

switch62:
    push bx
    push ax
    mov bx,[handle]
    cmp byte ptr [dirty62],0
    je clean62
    mov dx,[page62]
    xor cx,cx
    call seek32
    mov cx,128
    mov dx,1312
    call send
    mov byte ptr [dirty62],0
clean62:
    pop dx
    mov [page62],dx
    xor cx,cx
    call seek32
    mov dx,1312
    mov cx,128
read62:
    mov ah,0x3f
    int 0x21
    jc failed62
    or ax,ax
    jz failed62
    add dx,ax
    sub cx,ax
    jnz read62
    // Restore the body cursor. Partial output remains in its own buffer.
    mov dx,[written]
    .ifdef segmented
    mov cx,[written_hi]
    call seek_body
    .else
    call seek
    .endif
    pop bx
    ret
failed62:
    jmp failed
.endif
