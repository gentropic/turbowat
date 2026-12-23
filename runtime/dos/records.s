.set sent62,handle+22
.set dirty62,handle+26
.ifdef paged
.set row,1216
.set hot_rows,960
.set cache,1312
.else
.set row,200
.set hot_rows,256
.set cache,512
.endif
.set selected,row+4

// Negative addresses select a word column. Even selectors read the
// supplied row, odd selectors store a value in the previously selected row.
record62:
    neg bx
    cmp bx,1
    je prefix62
    mov ax,[bp+4]
    mov dx,[bp+6]
    cmp bx,2
    jne cell
    mov [selected],ax
    mov [selected+2],dx
    jmp accepted
cell:
    sub bx,4
    cmp bx,125
    ja bad_record
    test bl,1
    jz locate
    mov ax,[selected]
    mov dx,[selected+2]
locate:
    // First two rows are resident. The remaining rows use a cache.
    cmp dx,0x80
    jae bad_record
    or dx,dx
    jnz disk_row
    cmp ax,2
    jae disk_row
    mov cl,7
    shl ax,cl
    add bx,ax
    add bx,hot_rows
    jmp access_cell
disk_row:
    cmp ax,[row]
    jne replace
    cmp dx,[row+2]
    je row_loaded
replace:
    call switch62
row_loaded:
    add bx,cache
access_cell:
    test bl,1
    jz read_cell
    mov ax,[bp+4]
    mov dx,[bp+6]
    mov [bx-1],ax
    mov [bx+1],dx
    cmp bx,cache
    jb accepted62
    mov byte ptr [dirty62],1
accepted62:
    jmp accepted
read_cell:
    mov ax,[bx]
    mov dx,[bx+2]
    pop bp
    ret 8
bad_record:
    jmp failed

prefix62:
    mov cx,[bp+4]
    cmp cx,928
    ja bad_record
    add [sent62],cx
    adc word ptr [sent62+2],0
    mov dx,outbase
    mov bx,1
    call send
    jmp accepted

// Spool pairs contain 128 bytes of body then 128 bytes of records.
// Their logical offsets stay stable as either stream grows.
seek_row:
    mov dx,[row]
    mov cx,[row+2]
    sub dx,2
    sbb cx,0
    mov ch,cl
    mov cl,dh
    mov dh,dl
    mov dl,128
    jmp seek32

switch62:
    push bx
    push dx
    push ax
    mov bx,[handle+30]
    cmp byte ptr [dirty62],0
    je clean62
    call seek_row
    mov dx,cache
    mov cx,128
    call send
    mov byte ptr [dirty62],0
clean62:
    pop word ptr [row]
    pop word ptr [row+2]
    call seek_row
    mov dx,cache
    mov cx,128
read62:
    mov ah,0x3f
    int 0x21
    jc bad_record
    or ax,ax
    jz empty_tail
    add dx,ax
    sub cx,ax
    jnz read62
    pop bx
    ret
empty_tail:
    mov bx,dx
    mov byte ptr [bx],0
    inc dx
    loop empty_tail
    pop bx
    ret

// Reread a source byte outside the rolling history. Preserve the
// sequential refill cursor, including after a short read.
source_byte:
    xor bx,bx
    mov dx,[bp+4]
    mov cx,[bp+6]
    call seek32
    mov dx,patchbyte
    mov cx,1
    mov ah,0x3f
    int 0x21
    jc bad_record
    cmp ax,1
    jne bad_record
    mov dx,[1304]
    mov cx,[1306]
    sub dx,base
    sbb cx,0
    call seek32
    xor ax,ax
    mov al,[patchbyte]
    cwd
    pop bp
    ret 8
