;; Independent producer. Both accesses carry a static offset.
(module
  (memory (export "memory") 2 2)
  (func $id (param i32) (result i32)
    local.get 0)
  (func (export "run") (param i32) (result i32)
    local.get 0
    i32.const 0x89abcdef
    call $id
    i32.store offset=1 align=1
    local.get 0
    i32.load offset=1 align=1))
