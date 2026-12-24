# TW0 console on the twelve-operation CPU. Each line is one instruction.
# z, one and four stay constant. ip/sp/fp/base are the TW0 machine.
# u = opcode, x = right operand, v = word transfer, lr = helper return.
# Word helpers clobber a, b and k. They preserve x, y, t and u.
const z 0
const one 1
const four 4
const ip 0x4000
const base 0x10000
const fp 0
const sp 0x7fff4

next:
load8 u ip
add ip one
mov t u
const b 26
sub t b
jneg t regular
mov v u
const b 128
sub v b
jneg v small
const b 64
sub v b
jz z slot
small:
const b 55
mov v u
sub v b
jz z result

# Pop a common operand. Non-consuming handlers put it back.
regular:
const lr dispatch
jz z pop
dispatch:
mov x v
jz u stop
sub u one
jz u literal
sub u one
jz u slot
sub u one
jz u put
sub u one
jz u load
sub u one
jz u byte
sub u one
jz u store
sub u one
jz u store8
sub u one
mov t u
const b 7
sub t b
jneg t binary
mov u t
jz u eqz
sub u one
jz u less
sub u one
jz u greater
sub u one
jz u branch
sub u one
jz u bz
sub u one
jz u call
sub u one
jz u enter
sub u one
jz u ret
sub u one
jz u input
sub u one
jz u output
jz z exec

literal:
const lr immediate
jz z push
immediate:
const lr result
jz z fetchword

slot:
add v v
add v v
mov a fp
add a v
const lr result
jz z readword
put:
const lr putvalue
jz z pop
putvalue:
add x x
add x x
mov a fp
add a x
const lr next
jz z writeword

load:
mov a base
add a x
const lr result
jz z readword
byte:
add x base
load8 v x
jz z result
store:
const lr storevalue
jz z pop
storevalue:
mov a base
add a v
mov v x
const lr next
jz z writeword
store8:
const lr storebyte
jz z pop
storebyte:
add v base
store8 v x
jz z next

binary:
const lr combine
jz z pop
combine:
jz u plus
sub u one
jz u minus
sub u one
jz u multiply
sub u one
jz u band
sub u one
jz u bor
sub u one
jz u bxor
# Arithmetic right shift by the low five bits of x.
const t 31
and x t
const t 0x80000000
and t v
shift:
jz x result
shr v
add v t
sub x one
jz z shift
plus:
add v x
jz z result
minus:
sub v x
jz z result
multiply:
mov y v
mov v z
product:
jz x result
mov t x
and t one
jz t even
add v y
even:
add y y
shr x
jz z product
band:
and v x
jz z result
bor:
mov t v
and t x
xor v t
bxor:
xor v x
jz z result

eqz:
jz x yes
jz z no
less:
const lr compare
jz z pop
greater:
const lr reverse
jz z pop
reverse:
mov t v
mov v x
mov x t
# v < x. Subtract only for equal signs to avoid signed overflow.
compare:
mov t v
xor t x
jneg t sign
sub v x
sign:
jneg v yes
no:
mov v z
jz z result
yes:
mov v one
jz z result

branch:
const lr taken
jz z push
bz:
jz x taken
add ip four
jz z next
taken:
const lr relative
jz z fetchword
relative:
add ip v
jz z next
call:
const lr savepc
jz z push
savepc:
mov v ip
add v four
const lr taken
jz z push
enter:
mov v fp
const lr locals
jz z push
locals:
mov fp sp
clearcell:
jz x next
sub x one
mov v z
const lr clearcell
jz z push
ret:
const lr value
jz z pop
value:
mov y v
mov sp fp
const lr frame
jz z pop
frame:
mov fp v
const lr returnpc
jz z pop
returnpc:
mov ip v
add x x
add x x
add sp x
mov v y
jz z result

input:
const lr receive
jz z push
receive:
const a -1
load8 v a
sub a one
load8 t a
jz t result
const v -1
jz z result
output:
const a -1
store8 a x
jz z result

# EXEC(code, data, clear, arg), offsets relative to current base.
exec:
const lr count
jz z pop
count:
mov t v
const lr data
jz z pop
data:
mov y v
const lr code
jz z pop
code:
mov u v
mov v ip
const lr savebase
jz z push
savebase:
mov v base
const lr start
jz z push
start:
mov ip base
add ip u
add base y
mov v x
mov a base
clear:
jz t result
store8 a z
add a one
sub t one
jz z clear
stop:
const lr restore
jz z pop
restore:
mov base v
const lr resume
jz z pop
resume:
jz v poweroff
mov ip v
mov v x
jz z result
poweroff:
const a -2
store8 a x

# Transfer one little-endian word using byte accesses only.
fetchword:
mov a ip
add ip four
jz z readword
pop:
mov a sp
add sp four
readword:
add a four
sub a one
load8 v a
const k 3
readmore:
sub a one
load8 b a
add v v
add v v
add v v
add v v
add v v
add v v
add v v
add v v
add v b
sub k one
jz k done
jz z readmore
result:
const lr next
push:
sub sp four
mov a sp
writeword:
mov k four
writemore:
store8 a v
sub k one
jz k done
add a one
shr v
shr v
shr v
shr v
shr v
shr v
shr v
shr v
jz z writemore
done:
jmp lr
