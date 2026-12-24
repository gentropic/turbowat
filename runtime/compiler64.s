.intel_syntax noprefix
// Static Linux x86-64 compiler driver. Only compiler_run and its peers
// use the TurboWAT stack ABI. Service arguments are 8-byte stack slots,
// last argument nearest the return address. RSI is the shared memory.
// Fixed two-page code uses R11 for trap unwinding. Syscalls destroy R11.
.global _start
.equ base,2896
.equ block,4096
.equ max_input,0x7ffffffe-base
.equ capacity,8
.equ used,16

.bss
.balign 16
memory: .skip 131072
// Each vector is (pointer, allocated bytes, logical bytes).
source: .skip 24
// One independent (pointer, capacity) per word column.
records: .skip 32*16
prefix: .skip 24
body: .skip 24
cursor: .skip 8
selected: .skip 8
trap_sp: .skip 8
dest: .skip 8
temporary: .skip 8
input_stat: .skip 144
output_stat: .skip 144
digits: .skip 16

link_mode: .skip 4
bss_end:
.if bss_end-memory > 0x100000
.error "compiler data overlaps text mapping"
.endif

// LINK places this driver immediately after the ELF and program headers.
// These first two jumps are patched in every generation.
.text
driver:
compiler_run: .byte 0xe9
    .long 0
link_run: .byte 0xe9
    .long 0
    .byte 0xe9
    .long host_refill-.-4
    .byte 0xe9
    .long host_write-.-4
    .long bss_end-memory
_start:
    jmp start_args
    jmp host_read
    jmp host_job
start_args:
    cmp qword ptr [rsp],4
    jb ordinary
    mov rdi,[rsp+16]
    cmp word ptr [rdi],0x2d2d
    jne ordinary
    cmp dword ptr [rdi+2],0x656b616d
    jne ordinary
    cmp byte ptr [rdi+6],0
    jne ordinary
    mov dword ptr [link_mode],0x656b616d
    // Linux initial stack has consecutive NUL-terminated argument strings.
    mov rsi,[rsp+24]
    mov [source],rsi
    mov rcx,[rsp]
    mov rdi,[rsp+rcx*8]
    or rcx,-1
    xor eax,eax
    repne scasb
    sub rdi,rsi
    mov [source+used],rdi
    jmp link
ordinary:
    cmp qword ptr [rsp],2
    je open_input
    cmp qword ptr [rsp],4
    jne usage
    mov rax,[rsp+24]
    cmp word ptr [rax],0x6f2d
    jne usage
    cmp byte ptr [rax+2],0
    jne usage
    mov rax,[rsp+32]
    mov [dest],rax
open_input:
    mov rdi,[rsp+16]
    cmp byte ptr [rdi],45
    jne source_file
    cmp byte ptr [rdi+1],45
    jne source_file
    // Read the four command bytes only after checking string length.
    mov ecx,2
command_length:
    cmp byte ptr [rdi+rcx],0
    je source_file
    inc ecx
    cmp ecx,6
    jne command_length
    cmp byte ptr [rdi+6],0
    jne source_file
    mov eax,[rdi+2]
    cmp eax,0x6b6e696c
    je command
    cmp eax,0x68736168
    je command
    cmp eax,0x79706f63
    je command
    cmp eax,0x6e616c70
    je command
    cmp eax,0x74696d65
    je command
    cmp eax,0x73706564
    jne source_file
command:
    mov [link_mode],eax
    xor eax,eax
    jmp input_fd
source_file:
    xor esi,esi
    mov eax,2
    syscall
    test rax,rax
    js input_error
input_fd:
    mov r12,rax
    mov rdi,r12
    lea rsi,[input_stat]
    mov eax,5
    syscall
    test rax,rax
    js input_error
    cmp qword ptr [input_stat+48],max_input
    ja too_large
    lea rbx,[source]
read_input:
    mov rdx,[rbx+used]
    inc rdx
    call reserve
    mov rdi,r12
    mov rsi,[rbx]
    add rsi,[rbx+used]
    mov rdx,[rbx+capacity]
    sub rdx,[rbx+used]
    xor eax,eax
    syscall
    cmp rax,-4
    je read_input
    test rax,rax
    js input_error
    jz compile
    add [rbx+used],rax
    cmp qword ptr [rbx+used],max_input
    ja too_large
    jmp read_input
compile:
    mov rdi,r12
    mov eax,3
    syscall
    cmp dword ptr [link_mode],0
    jne link
    lea rsi,[memory]
    mov dword ptr [rsi],base
    mov dword ptr [rsi+4],32
    mov dword ptr [rsi+8],0x7fffffff-32
    mov dword ptr [rsi+1296],block
    call invoke
    mov rdx,rax
    shr rdx,32
    jnz internal_error
    test eax,eax
    js diagnostic
    mov rdx,[source+used]
    cmp rdx,[cursor]
    jne internal_error
    sub rax,[body+used]
    jb internal_error
    sub rax,[prefix+used]
    cmp rax,1280
    ja internal_error
    mov r14,rax
    jmp publish

invoke:
    push rbp
    mov r11,rsp
    mov [trap_sp],r11
    push qword ptr [source+used]
    call compiler_run
    pop rbp
    ret

// Only the linker needs a growable wasm32 address space. Reserve its
// maximum without committing pages. RSI-4 records growth since page two.
link:
    mov r12,[source+used]
    add r12,4096
    cmp r12,0x7fff0000
    ja too_large
    xor edi,edi
    mov rsi,0x100001000
    mov edx,3
    mov r10d,0x4022
    mov r8,-1
    xor r9d,r9d
    mov eax,9
    syscall
    cmp rax,-4095
    jae memory_error
    lea r15,[rax+4096]
    lea rdi,[r15+4096]
    mov rsi,[source]
    mov rcx,[source+used]
    rep movsb
    lea r10,[r12+65535]
    shr r10,16
    cmp r10d,2
    jae pages_ready
    mov r10d,2
pages_ready:
    lea eax,[r10-2]
    mov [r15-4],eax
    mov eax,[link_mode]
    mov [r15+1080],eax
    mov rsi,r15
    call invoke_link
    cmp dword ptr [link_mode],0x656b616d
    jne linked
    mov edi,eax
    jmp exit
linked:
    mov rdx,rax
    shr rdx,32
    jnz internal_error
    test eax,eax
    jle link_error
    mov edx,[rsi+4]
    cmp rdx,r12
    jne internal_error
    add rdx,rax
    shl r10,16
    cmp rdx,r10
    ja internal_error
    add rsi,r12
    mov [body],rsi
    mov [body+used],rax
    xor r14d,r14d
    jmp publish

invoke_link:
    push rbp
    mov r11,rsp
    push qword ptr [source+used]
    call link_run
    pop rbp
    ret

// RBX = vector, RDX = required end (at most 2^33 for signed rows).
// Anonymous mapping growth supplies zeroes and leaves old data intact.
// R12..R15 and RBP survive. No outstanding pointer may span a resize.
reserve:
    cmp rdx,[rbx+capacity]
    jbe reserved
    mov rax,[rbx+capacity]
    test rax,rax
    jnz double
    mov eax,4096
    jmp check_size
double:
    add rax,rax
check_size:
    cmp rax,rdx
    jb double
    mov rsi,[rbx+capacity]
    mov [rbx+capacity],rax
    test rsi,rsi
    jnz grow
    xor edi,edi
    mov rsi,rax
    mov edx,3
    mov r10d,0x22
    mov r8,-1
    xor r9d,r9d
    mov eax,9
    syscall
    jmp mapped
grow:
    mov rdi,[rbx]
    mov rdx,rax
    mov r10d,1
    mov eax,25
    syscall
mapped:
    cmp rax,-4095
    jae memory_error
    mov [rbx],rax
reserved:
    ret

host_refill:
    mov ecx,[rsp+8]
    cmp ecx,block
    ja internal_error
    mov rax,[cursor]
    lea rdx,[rax+rcx]
    cmp rdx,[source+used]
    ja internal_error
    mov [cursor],rdx
    mov rsi,[source]
    add rsi,rax
    lea rdi,[memory+base]
    mov eax,ecx
    rep movsb
    lea rsi,[memory]
    ret 8

host_write:
    mov r12d,[rsp+16]
    mov r13d,[rsp+8]
    test r12d,r12d
    jg patch
    jz reread
    cmp r12d,-1
    je flush
    cmp r12d,-2
    je select_row
    // Even selectors read a supplied row. Odd ones store to selected.
    neg r12d
    sub r12d,4
    cmp r12d,125
    ja internal_error
    test r12d,2
    jnz internal_error
    test r12d,1
    jnz store_cell
    test r13d,r13d
    js internal_error
    shl r13,2
    lea rbx,[records+r12*4]
    cmp r13,[rbx+capacity]
    jae zero
    mov rax,[rbx]
    mov eax,[rax+r13]
    ret 16
select_row:
    test r13d,r13d
    js internal_error
    shl r13,2
    mov [selected],r13
    jmp zero
store_cell:
    dec r12
    lea rbx,[records+r12*4]
    mov r12,[selected]
    lea rdx,[r12+4]
    call reserve
    mov rax,[rbx]
    mov [rax+r12],r13d
    jmp zero
reread:
    cmp r13,[source+used]
    jae internal_error
    mov rax,[source]
    movzx eax,byte ptr [rax+r13]
    ret 16
flush:
    cmp r13,1280
    ja internal_error
    lea rbx,[prefix]
    mov r12,[rbx+used]
    lea rdx,[r12+r13]
    cmp rdx,0x7fffffff
    ja internal_error
    mov [rbx+used],rdx
    call reserve
    mov rdi,[rbx]
    add rdi,r12
    lea rsi,[memory+32]
    mov rcx,r13
    rep movsb
    jmp zero
patch:
    sub r12,32
    lea rbx,[body]
    cmp r12,[rbx+used]
    ja internal_error
    jb put_byte
    lea rdx,[r12+1]
    mov [rbx+used],rdx
    call reserve
put_byte:
    mov rax,[rbx]
    mov [rax+r12],r13b
zero:
    lea rsi,[memory]
    mov r11,[trap_sp]
    xor eax,eax
    ret 16

// Only publish after MODULE.run succeeds and the spool lengths agree.
// Named output uses exclusive creation and a same-directory rename.
publish:
    mov r15d,1
    mov rdi,[dest]
    test rdi,rdi
    jz stream
    lea rsi,[output_stat]
    mov eax,6                         // lstat
    syscall
    cmp rax,-2
    je new_file
    test rax,rax
    js output_error
    mov eax,[output_stat+24]
    and eax,0xf000
    cmp eax,0x8000
    jne output_error
    mov rax,[input_stat]
    cmp rax,[output_stat]
    jne new_file
    mov rax,[input_stat+8]
    cmp rax,[output_stat+8]
    je output_error
new_file:
    // Turn an output size limit into EFBIG so the temporary is removed.
    mov eax,13                       // rt_sigaction(SIGXFSZ, SIG_IGN)
    mov edi,25
    lea rsi,[ignore_signal]
    xor edx,edx
    mov r10d,8
    syscall
    test rax,rax
    js output_error
    mov rsi,[dest]
    mov rdi,rsi
    mov rcx,-1
    xor eax,eax
    repne scasb
    sub rdi,rsi
    lea rcx,[rdi-1]
    sub rsp,rcx
    sub rsp,16
    mov rdi,rsp
    rep movsb
    mov rax,0x706d7477742e        // .twtmp and NUL
    mov [rdi],rax
    mov rdi,rsp
    mov esi,193                    // WRONLY | CREAT | EXCL
    mov edx,384                    // user read/write
    cmp dword ptr [link_mode],0x6b6e696c
    jne create
    mov edx,448                    // rebuilt executable, user rwx
create:
    mov eax,2
    syscall
    test rax,rax
    js output_error
    mov [temporary],rsp
    mov r15,rax
stream:
    mov rsi,[prefix]
    mov rdx,[prefix+used]
    call send
    lea rsi,[memory+32]
    mov rdx,r14
    call send
    mov rsi,[body]
    mov rdx,[body+used]
    call send
    mov rdi,r15
    mov eax,3
    syscall
    test rax,rax
    js output_error
    mov rdi,[temporary]
    test rdi,rdi
    jz success
    mov rsi,[dest]
    mov eax,82
    syscall
    test rax,rax
    js output_error
success:
    xor edi,edi
    jmp exit

send:
    test rdx,rdx
    jz sent
    mov rdi,r15
    mov eax,1
    syscall
    cmp rax,-4
    je send
    test rax,rax
    jle output_error
    add rsi,rax
    sub rdx,rax
    jmp send
sent:
    ret

// Diagnostics use the same numeric status and byte position as tw.js.
diagnostic:
    neg eax
    mov r12d,eax
    mov r15d,2
    lea rsi,[compiler_message]
    mov edx,15
    call send
    mov eax,r12d
    call number
    lea rsi,[position_message]
    mov edx,9
    call send
    mov eax,[memory+24]
    call number
    lea rsi,[memory+32]
    mov edx,[memory+1252]
    call send
    lea rsi,[newline]
    mov edx,1
    call send
    mov edi,r12d
    jmp exit
number:
    lea rsi,[digits+16]
    mov ebx,10
1:  xor edx,edx
    div ebx
    add dl,48
    dec rsi
    mov [rsi],dl
    test eax,eax
    jnz 1b
    lea rdx,[digits+16]
    sub rdx,rsi
    jmp send

output_error:
    mov rdi,[temporary]
    test rdi,rdi
    jz report_output
    mov eax,87
    syscall
.macro error label,code,msg
\label:
    mov r12d,\code
    lea rsi,[1f]
    mov edx,2f-1f
    jmp report
1:  .ascii "\msg\n"
2:
.endm
error report_output,74,"Cannot write output"
error input_error,66,"Cannot read source"
error too_large,65,"Source exceeds signed compiler offsets"
error memory_error,71,"Cannot grow compiler storage"
error internal_error,70,"Invalid compiler workspace or trap"
error link_error,72,"Cannot link compiler bundle"
error usage,64,"Usage: twc source.tw [-o output.wasm] | twc --link [-o twc] < bundle"
report:
    mov edi,2
    mov eax,1
    syscall
    mov edi,r12d
exit:
    mov eax,60
    syscall
    ud2
.balign 8
ignore_signal: .quad 1,0,0,0
compiler_message: .ascii "Compiler error "
position_message: .ascii " at byte "
newline: .byte 10
// Trusted linker service. read(path,dst,capacity) returns the bytes
// read, -2 if the buffer filled or -1 for a missing/unreadable file.
host_read:
    mov edi,[rsp+24]
    add rdi,rsi
    mov r9d,[rsp+16]
    add r9,rsi
    mov r8d,[rsp+8]
    add r8,r9
    push r11
    push rsi
    mov esi,2048
    mov eax,2
    syscall
    test rax,rax
    js read_missing
    mov rdi,rax
    mov rsi,r9
read_chunk:
    mov rdx,r8
    sub rdx,rsi
    jz read_full
    xor eax,eax
    syscall
    cmp rax,-4
    je read_chunk
    test rax,rax
    js read_error
    jz read_done
    add rsi,rax
    jmp read_chunk
read_error:
    mov edx,-1
    jmp read_close
read_full:
    mov edx,-2
    jmp read_close
read_done:
    sub rsi,r9
    mov edx,esi
read_close:
    mov eax,3
    syscall
    mov eax,edx
    jmp read_return
read_missing:
    mov eax,-1
read_return:
    pop rsi
    pop r11
    ret 24
// Private JOBS hook. Negative first/second arguments denote offsets.
// wait4 needs a null fourth argument. execve expands four argv slots.
host_job:
    mov eax,[rsp+32]
    mov edi,[rsp+24]
    mov edx,[rsp+8]
    push r11
    push r10
    push rsi
    xor r10d,r10d
    test edi,edi
    jns first_ready
    neg edi
    add rdi,rsi
first_ready:
    mov ecx,[rsp+40]
    test ecx,ecx
    jns second_ready
    neg ecx
    add rcx,rsi
second_ready:
    cmp eax,59
    jne invoke_job
    xor r8d,r8d
expand_arg:
    mov r9d,[rcx+r8*8]
    test r9d,r9d
    jz invoke_job
    add r9,rsi
    mov [rcx+r8*8],r9
    inc r8d
    cmp r8d,4
    jb expand_arg
invoke_job:
    mov rsi,rcx
    syscall
    pop rsi
    pop r10
    pop r11
    ret 32
driver_end:
