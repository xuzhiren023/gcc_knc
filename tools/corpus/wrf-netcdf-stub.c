/* S15-02: classic-only netCDF-C 4.9.2: libdispatch/dcopy.c calls NC_find_equal_type outside its USE_NETCDF4 guard,
   but the function is defined only inside it. User-defined types do not exist in classic files. */
#include <netcdf.h>
int NC_find_equal_type(int ncid1, nc_type xtype1, int ncid2, nc_type *xtype2)
{
    (void)ncid1; (void)xtype1; (void)ncid2; (void)xtype2;
    return NC_EBADTYPE;
}
