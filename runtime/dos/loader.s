.intel_syntax noprefix
.code16
.arch i8086
.text
// E18. Trusted dense filter in the current directory, stdin/stdout files.
// DS is the data allocation, SS is separate. ES points outside the guest.
// The E17 reader and the largest possible prefix end at 3365.
.ifdef objects
// E42. AWL writes through the host, so outbase is a logical offset.
.set block,256
.set handle,base+block
.set buffer,handle+32
.set outbase,base+block
.set object_handle,handle+8
.set list_byte,handle+10
.else
.ifdef imports
// E38. 112-byte input and output buffers. The final Wasm prefix reuses
// the expired local name table. Only the streamed body lives on disk.
.ifdef packed
.set block,64
.else
.set block,112
.endif
.set handle,base+block
.set buffer,handle+32
.set outbase,32
// 181 original + 7 framing + 128 name bytes + at most 32 imports.
.ifdef named
// E43. Replace the six-byte run record with up to 48 public names.
.ifdef packed
// E44. Fixed sections, types, function vector, import framing,
// packed pool and at most two extra bytes per function.
.ifdef wide
// E45 adds four possible count bytes and 125 wider export indices.
.set prefix_limit,54+73+253+7+1552+2*253+4+125
.else
.set prefix_limit,54+73+126+7+1680+2*126
.endif
.else
.set prefix_limit,348-6+48*34
.endif
.else
.set prefix_limit,348
.endif
.else
.set block,512
.ifdef wide69
.set handle,base+block
.set buffer,handle+32
.else
.set handle,3366
.set buffer,3392
.endif
.set outbase,base+block
.set prefix_limit,181
.endif
.endif
.set written,handle+2
// Keep the DOS 2 scratch path intact.
.set written_hi,handle+28
.set used,handle+4
.set patchbyte,handle+6
.set scratch,handle+8
.set spool,scratch+5

start:
    cld
    .ifdef image_path
    xor bx,bx
    mov bl,[0x80]
trim_tail:
    or bx,bx
    jz use_default
    cmp byte ptr [bx+0x80],32
    ja have_path
    dec bx
    jmp trim_tail
have_path:
    mov byte ptr [bx+0x81],0
    mov si,0x81
skip_space:
    lodsb
    cmp al,32
    jbe skip_space
    dec si
    mov dx,si
    jmp open_image
use_default:
    .endif
    push cs
    pop ds
    mov dx,offset filename
    .ifdef phases64
    call phase64
    jmp loaded
phase64:
    .endif
open_image:
    mov ax,0x3d00
    int 0x21
    .ifdef image_path
    push cs
    pop ds
    .endif
    jc bad_load
    mov bx,ax
    mov dx,offset raw
    .ifdef overlays
    mov [image61],bx
    mov cx,resident
    call read61
    jc bad_load
    .else
    mov cx,capacity
load_more:
    push cx
    mov ah,0x3f
    int 0x21
    pop cx
    jc bad_load
    or ax,ax
    jz complete
    add dx,ax
    sub cx,ax
    jnz load_more
    jmp bad_load
complete:
    sub dx,offset raw
    cmp dx,70
    jb bad_load
    mov ah,0x3e
    int 0x21
    jc bad_load
    .endif
    // The first two functions are refill and write. Leave the shared
    // subtraction helper inside the first stub intact.
    cmp word ptr [raw+6],0x8955
    jne bad_load
    cmp word ptr [raw+45],0x8955
    jne bad_load
    cmp word ptr [raw+43],4
    jne bad_load
    cmp word ptr [raw+67],8
    jne bad_load
    mov byte ptr [raw+6],0xe9
    mov word ptr [raw+7],refill-(raw+9)
    mov byte ptr [raw+45],0xe9
    mov word ptr [raw+46],write-(raw+48)
    .ifdef phases64
    ret
    .else
    jmp loaded
    .endif
bad_load:
    .ifdef phases64
    cmp byte ptr cs:[second64],0
    je 1f
    pop ax
    pop ds
    jmp failed
1:
    .endif
    mov ax,0x4cfe
    int 0x21
    .ifdef phases64
second64: .byte 0
tail64: .asciz "FIN.BIN"
    .endif
filename:
    .if tool==77
    .ascii "MKWAT.BIN\0"
    .else
    .ifdef application_tools
    .ascii "AW"
    .else
    .ascii "TW"
    .endif
    .byte tool,46,66,73,78,0
    .endif
loaded:
    mov ax,cs
    add ax,offset paragraphs
    mov ds,ax
    mov es,ax
    xor di,di
    xor ax,ax
    mov cx,(buffer+block)/2
    rep stosw
    mov ax,0x7000
    mov es,ax
    mov word ptr [0],base
    mov word ptr [4],outbase
    .ifdef segmented
    // Positive i32 stream positions include outbase.
    mov word ptr [8],-1-outbase
    mov word ptr [10],0x7fff
    .else
    mov word ptr [8],65535
    .endif
    .ifdef elf_profile
    mov word ptr [24],elf_profile
    .endif
    mov word ptr [slot],block
    mov word ptr [handle],1
    .if tool==69
    mov word ptr [14],0x4f54
    mov word ptr [36],0x2d03
    .ifdef speed_output
    mov word ptr [38],0x324f
    .else
    .ifdef compact58
    mov word ptr [38],0x634f
    .else
    mov word ptr [38],0x7a4f
    .endif
    .endif
    .endif
    .ifdef records
    // E20. The zeroed workspace holds "TW18\TW18.$$$". Only DOS 2
    // uses the directory. Its separator doubles as the ownership flag.
    mov word ptr [spool],0x5754
    mov word ptr [spool+2],0x3831
    mov word ptr [spool+4],0x242e
    mov word ptr [spool+6],0x2424
    mov ax,0x3000
    int 0x21
    cmp al,2
    jb bad_load
    je dos2
    mov dx,spool
    xor cx,cx
    mov ah,0x5b
    int 0x21
    jc bad_load
    jmp opened
dos2:
    // AH=3Ch can truncate. Use it only inside a new directory.
    mov word ptr [scratch],0x5754
    mov word ptr [scratch+2],0x3831
    mov dx,scratch
    mov ah,0x39
    int 0x21
    jc bad_load
    mov byte ptr [scratch+4],0x5c
    mov dx,scratch
    xor cx,cx
    mov ah,0x3c
    int 0x21
    jnc opened
    mov al,254
    push ax
    jmp remove_dir
opened:
    mov [handle+30],ax
    .ifdef paged
    mov [handle],ax
    .endif

    .endif
    .ifdef objects
    // The project list and individual objects are read sequentially.
    xor ax,ax
    xor dx,dx
    .else
    xor bx,bx
    xor cx,cx
    xor dx,dx
    mov ax,0x4202
    int 0x21
    jc failed
    push dx
    push ax
    xor dx,dx
    call seek
    pop ax
    pop dx
    .endif
    .ifdef timed57
    push ax
    push dx
    xor ah,ah
    int 0x1a
    mov cs:[clock57],dx
    mov cs:[clock57+2],cx
    pop dx
    pop ax
    .endif
    call raw
    .ifdef phases64
    // The parser has returned. No return IP points into the old image.
    // Retain DS, the name cache and the body spool for prefix emission.
    or dx,dx
    jnz 1f
    push ds
    push cs
    pop ds
    inc byte ptr [second64]
    mov dx,offset tail64
    call phase64
    pop ds
    xor ax,ax
    cwd
    call raw
1:
    .endif
    .ifdef timed57
    push ax
    push dx
    xor ah,ah
    int 0x1a
    mov cs:[clock57+4],dx
    mov cs:[clock57+6],cx
    pop dx
    pop ax
    .endif
    .ifdef segmented
    test dx,0x8000
    .else
    or dx,dx
    .endif
    .ifdef named
    jz 1f
    neg ax
    jmp done
1:
    .else
    jnz failed
    .endif
    .ifdef segmented
    push dx
    .endif
    push ax
    call flush
    pop cx
    .ifdef segmented
    pop dx
    sub cx,[written]
    sbb dx,[written_hi]
    .ifdef records
    sub cx,[sent62]
    sbb dx,[sent62+2]
    .endif
    jne failed
    .else
    sub cx,[written]
    .endif
    .if tool==67
    // Write the final prefix, then copy the body spool sequentially.
    .ifdef records
    cmp cx,928
    ja failed
    .endif
    cmp cx,prefix_limit
    ja failed
    mov dx,outbase
    mov bx,1
    call send
    .ifdef paged
    xor si,si
    xor di,di
copy_body:
    mov bx,[handle]
    mov cx,di
    mov dx,si
    call seek_body
    mov cx,[written]
    mov ax,[written_hi]
    sub cx,si
    sbb ax,di
    jc failed
    or ax,ax
    jnz full_block
    jcxz copied_body
    cmp cx,block
    jbe read_body
full_block:
    mov cx,block
read_body:
    mov dx,buffer
    push cx
    call read61
    pop cx
    jc failed
    add si,cx
    adc di,0
    mov dx,buffer
    mov bx,1
    call send
    jmp copy_body
copied_body:
    xor ax,ax
    .else
    mov bx,[handle]
    xor dx,dx
    call seek
    mov si,[written]
copy:
    mov cx,block
    mov dx,buffer
    mov bx,[handle]
    mov ah,0x3f
    int 0x21
    jc failed
    or ax,ax
    jz copied
    sub si,ax
    .ifdef segmented
    sbb word ptr [written_hi],0
    .endif
    jc failed
    mov cx,ax
    mov bx,1
    call send
    jmp copy
copied:
    .ifdef segmented
    or si,[written_hi]
    .else
    or si,si
    .endif
    .endif
    .endif
    jnz failed
    xor al,al
    jmp done
failed:
    mov al,255
done:
    .ifdef records
    push ax
    mov bx,[handle+30]
    mov ah,0x3e
    int 0x21
    jc bad_exit
    mov dx,spool
    cmp byte ptr [scratch+4],0
    je erase
    mov dx,scratch
erase:
    mov ah,0x41
    int 0x21
    jc bad_exit
    cmp byte ptr [scratch+4],0
    je cleaned
remove_dir:
    mov byte ptr [scratch+4],0
    mov dx,scratch
    mov ah,0x3a
    int 0x21
    jc bad_exit
cleaned:
    pop ax
    .ifdef timed57
    // A benchmark record is Wasm followed by two BIOS timestamps.
    or al,al
    jnz bad_exit
    push cs
    pop ds
    mov dx,offset clock57
    mov cx,8
    mov bx,1
    mov ah,0x40
    int 0x21
    jc bad_exit
    cmp ax,8
    jne bad_exit
    xor ax,ax
    .endif
    .endif
    mov ah,0x4c
    int 0x21
bad_exit:
    mov ax,0x4cff
    int 0x21
    .ifdef timed57
clock57: .space 8
    .endif

// Seek BX to unsigned offset DX.
seek:
    xor cx,cx
    .ifdef paged
    or bx,bx
    jz seek32
seek_body:
    // Double the page number, keeping the byte offset within the page.
    mov al,dl
    and al,127
    shl dx,1
    rcl cx,1
    test cx,0x8000
    jnz failed
    mov dl,al
    .endif
seek32:
    mov ax,0x4200
    int 0x21
    jc failed
    ret
// Write all CX bytes from DS:DX. A zero count is never a truncate request.
send:
    jcxz sent
    mov ah,0x40
    int 0x21
    jc failed
    or ax,ax
    jz failed
    add dx,ax
    sub cx,ax
    jnz send
sent:
    ret
flush:
    mov bx,[handle]
    .ifdef paged
    mov dx,[written]
    mov cx,[written_hi]
    call seek_body
    .endif
    mov dx,buffer
    mov cx,[used]
    add [written],cx
    .ifdef segmented
    adc word ptr [written_hi],0
    .endif
    mov word ptr [used],0
    jmp send

refill:
    push bp
    mov bp,sp
    mov cx,[bp+4]
    mov dx,base
    .ifdef objects
    cmp cx,-1
    je project_byte
    cmp cx,-2
    je close_object
    .ifdef incremental
    cmp cx,-3
    je open_cache
    cmp cx,-4
    je close_cache
    cmp cx,-5
    je read_cache
    .endif
    jcxz open_object
    mov bx,[object_handle]
    .else
    xor bx,bx
    .endif
    mov ah,0x3f
    int 0x21
    jc failed
refilled:
    xor dx,dx
    pop bp
    ret 4

    .ifdef objects
project_byte:
    xor bx,bx
    mov cx,1
    mov dx,list_byte
    mov ah,0x3f
    int 0x21
    jc failed
    or ax,ax
    jz list_end
    mov al,[list_byte]
    jmp refilled
list_end:
    dec ax
    cwd
    pop bp
    ret 4
    .ifdef incremental
.set cache_handle,handle+14
open_cache:
    mov ax,0x3d00
    int 0x21
    jc absent
    mov [cache_handle],ax
    xor ax,ax
    jmp refilled
close_cache:
    mov bx,[cache_handle]
    jmp close_handle
read_cache:
    mov bx,[cache_handle]
    mov cx,256
    mov dx,256
    mov ah,0x3f
    int 0x21
    jc failed
    jmp refilled
absent:
    cmp ax,2
    jne failed
    xor ax,ax
    jmp list_end
    .endif
open_object:
    mov ax,0x3d00
    int 0x21
    .ifdef incremental
    jc absent
    .else
    jc object_error
    .endif
    mov [object_handle],ax
    xor ax,ax
    jmp refilled
close_object:
    mov bx,[object_handle]
close_handle:
    mov ah,0x3e
    int 0x21
    jc object_error
    xor ax,ax
    jmp refilled
object_error:
    jmp failed
    .endif

write:
    push bp
    mov bp,sp
    mov bx,[bp+8]
    .ifdef records
    cmp word ptr [bp+10],-1
    je record62
    or bx,bx
    jnz body_write
    cmp word ptr [bp+10],0
    je source_byte
body_write:
    .endif
    .ifdef segmented
    mov dx,[bp+10]
    sub bx,outbase
    sbb dx,0
    jc failed_write
    mov al,[bp+4]
    sub bx,[written]
    sbb dx,[written_hi]
    jc earlier
    jnz failed_write
    .else
    sub bx,outbase
    mov al,[bp+4]
    sub bx,[written]
    jc earlier
    .endif
    cmp bx,[used]
    ja failed_write
    mov [buffer+bx],al
    jb accepted
    inc word ptr [used]
    cmp word ptr [used],block
    jb accepted
    call flush
    jmp accepted
earlier:
    mov [patchbyte],al
    add bx,[written]
    .ifdef segmented
    adc dx,[written_hi]
    mov cx,dx
    .endif
    mov dx,bx
    mov bx,[handle]
    .ifdef segmented
    .ifdef paged
    call seek_body
    .else
    call seek32
    .endif
    .else
    call seek
    .endif
    mov dx,patchbyte
    mov cx,1
    call send
    mov dx,[written]
    .ifdef segmented
    mov cx,[written_hi]
    .ifdef paged
    call seek_body
    .else
    call seek32
    .endif
    .else
    call seek
    .endif
accepted:
    xor ax,ax
    cwd
    pop bp
    ret 8
failed_write:
    jmp failed

.ifdef records
.include "records.s"
// Keep gate offsets relative to raw identical across storage adapters.
.balign 16,0
.endif
.ifdef overlays
.include "overlays.s"
.endif
.balign 16,0
raw:
.set paragraphs,(.-start+capacity)/16
