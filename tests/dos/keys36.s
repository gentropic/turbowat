.intel_syntax noprefix
.code16
.arch i8086
.text
// 86Box test guest only. Queue "Ada" or menu choices in an empty XT BIOS
// keyboard buffer so MS-DOS reads from CON with its normal line editing.
    mov ax,0x40
    mov ds,ax
    cli
    mov ax,[0x1a]
    cmp ax,[0x1c]
    jne busy
    mov word ptr [0x1a],0x1e
    .ifdef menu
    mov word ptr [0x1e],0x0231
    mov word ptr [0x20],0x1c0d
    mov word ptr [0x22],0x0332
    mov word ptr [0x24],0x1c0d
    mov word ptr [0x26],0x1071
    mov word ptr [0x28],0x1c0d
    mov word ptr [0x1c],0x2a
    .else
    mov word ptr [0x1e],0x1e41
    mov word ptr [0x20],0x2064
    mov word ptr [0x22],0x1e61
    mov word ptr [0x24],0x1c0d
    mov word ptr [0x1c],0x26
    .endif
    sti
    mov ax,0x4c00
    int 0x21
busy:
    sti
    mov ax,0x4c01
    int 0x21
