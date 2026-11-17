; benchmark generated from python API
(set-info :status unknown)
(declare-fun c_iso_usd () (_ BitVec 64))
(declare-fun c_main_usd () (_ BitVec 64))
(declare-fun borrowed_usd () (_ BitVec 64))
(assert
 (= (_ bv100000000000 64) c_iso_usd))
(assert
 (= (_ bv1000000000 64) c_main_usd))
(assert
 (let ((?x11 (bvudiv (bvadd (bvmul c_iso_usd (_ bv5000 64)) (bvmul c_main_usd (_ bv8000 64))) (_ bv10000 64))))
 (bvuge ?x11 borrowed_usd)))
(assert
 (= (_ bv45000000000 64) borrowed_usd))
(assert
 (bvugt borrowed_usd (_ bv10000000000 64)))
(check-sat)
