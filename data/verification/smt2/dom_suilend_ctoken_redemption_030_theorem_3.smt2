; benchmark generated from python API
(set-info :status unknown)
(assert
 (let ((?x156 (bvadd (_ bv1 64) (_ bv1000000000 64))))
(let ((?x27 (bvudiv (bvmul (_ bv1500000000 64) (_ bv1 64)) ?x156)))
(let ((?x32 (bvadd (_ bv1 64) ?x27)))
(let ((?x17 (bvudiv (bvmul (_ bv1 64) (bvadd ?x156 (_ bv1500000000 64))) ?x32)))
(let ((?x26 (bvsub ?x17 ?x156)))
(bvugt ?x26 (_ bv0 64))))))))
(check-sat)
