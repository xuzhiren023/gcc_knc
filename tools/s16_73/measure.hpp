#pragma once
#include "SparseMatrix.hpp"

long long spmv_now_ns();
void spmv_record_setup(int rows, long long ns);
void spmv_finish(const SparseMatrix &a, Vector &input, Vector &output,
                 const Vector &solution);
