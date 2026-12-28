# 用法: python3 fetch_overture.py addresses address number,street,address_levels,country,bbox
#       python3 fetch_overture.py transportation segment names,geometry,class,bbox
import pyarrow.dataset as ds,pyarrow.fs as fs,pyarrow.parquet as pq,pyarrow as pa,pyarrow.compute as pc,sys,os,time
from concurrent.futures import ThreadPoolExecutor
try:S=fs.S3FileSystem(anonymous=True,region='us-west-2',proxy_options=os.environ.get('HTTPS_PROXY'),tls_ca_file_path='/root/.ccr/ca-bundle.crt')
except TypeError:
    fs.initialize_s3; S=fs.S3FileSystem(anonymous=True,region='us-west-2',proxy_options=os.environ.get('HTTPS_PROXY'))
t0=time.time()
th,ty,cols=sys.argv[1:4]
d=f'overturemaps-us-west-2/release/2026-12-16.0/theme={th}/type={ty}/'
L=[f.path for f in S.get_file_info(fs.FileSelector(d)) if f.size]
print(len(L),'files',flush=True)
X0,X1,Y0,Y1=120.42,121.5,23.98,24.46
def one(p):
    f=pq.ParquetFile(S.open_input_file(p));m=f.metadata;ix={m.schema.column(i).path:i for i in range(m.num_columns)};out=[]
    for g in range(m.num_row_groups):
        r=m.row_group(g);s=lambda k:r.column(ix['bbox.'+k]).statistics
        if s('xmin').max<X0 or s('xmin').min>X1 or s('ymin').max<Y0 or s('ymin').min>Y1:continue
        t=f.read_row_group(g,columns=cols.split(','));b=t['bbox'].combine_chunks()
        x,y=b.field('xmin'),b.field('ymin')
        out.append(t.filter(pc.and_(pc.and_(pc.greater(x,X0),pc.less(x,X1)),pc.and_(pc.greater(y,Y0),pc.less(y,Y1)))))
    return out
with ThreadPoolExecutor(16) as e:o=[t for r in e.map(one,L) for t in r]
T=pa.concat_tables(o);pq.write_table(T,ty+'.parquet');print(ty,T.num_rows,round(time.time()-t0),T.slice(0,2).to_pylist())
