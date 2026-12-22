.intel_syntax noprefix
.code16
.arch i8086
.text
// DOS COM. Return conventional KiB and the largest free block in paragraphs.
// Shrink to 512 bytes including PSP and stack before asking DOS for memory.
    mov sp,512
    mov bx,32
    mov ah,0x4a
    int 0x21
    jc failed
    int 0x12
    mov [0x80],ax
    mov bx,0xffff
    mov ah,0x48
    int 0x21
    jnc failed
    cmp ax,8
    jne failed
    mov [0x82],bx
    .ifdef version
    mov ax,0x3000
    int 0x21
    mov [0x84],ax
    .set length,6
    .else
    .set length,4
    .endif
    mov dx,0x80
    mov cx,length
    mov bx,1
    mov ah,0x40
    int 0x21
    jc failed
    cmp ax,length
    jne failed
    mov ax,0x4c00
    int 0x21
failed:
    mov ax,0x4c01
    int 0x21
