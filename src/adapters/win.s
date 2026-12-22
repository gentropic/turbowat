// Fixed PE32 layout. The image writer emits the corresponding IAT.
.intel_syntax noprefix
.code32
.text
.set messagebox,0x411050
.set terminate,0x411058
.set guest,0x412000
.set textbuf,0x432000
.set caption,0x4110e0
start:
    mov esi,guest
    push 0
    call tw_run
    and eax,255
    push eax
    call DWORD PTR [terminate]
host_trap:
    push 2
    call DWORD PTR [terminate]
host_visit:
    push DWORD PTR [esp+4]
    call tw_callback
    ret 4
host_write:
    push ebp
    mov ebp,esp
    mov ecx,[ebp+8]
    test ecx,ecx
    jz bad
    cmp ecx,255
    ja bad
    mov edx,131072
    sub edx,ecx
    mov eax,[ebp+12]
    cmp eax,edx
    ja bad
    lea edx,[esi+eax]
    xor edi,edi
widen:
    movzx eax,BYTE PTR [edx+edi]
    cmp eax,32
    jb bad
    cmp eax,126
    ja bad
    mov WORD PTR [textbuf+edi*2],ax
    inc edi
    loop widen
    mov WORD PTR [textbuf+edi*2],0
    push 0
    push caption
    push textbuf
    push 0
    call DWORD PTR [messagebox]
    test eax,eax
    jz bad
    mov eax,[ebp+8]
    jmp done
bad:
    mov eax,-1
done:
    leave
    ret 8
.include "guest.inc"
