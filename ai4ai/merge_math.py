"""Newly authored two-model interpolation primitives, with bounded temporaries."""
import math

def moments(a,b,block=1048576):
    aa=bb=ab=0.
    for x,y in zip(a.reshape(-1).split(block),b.reshape(-1).split(block)):
        x=x.double();y=y.double();aa+=x.square().sum().item();bb+=y.square().sum().item();ab+=(x*y).sum().item()
    return aa,bb,ab

def interpolate(a,b,alpha,algorithm):
    if a.shape!=b.shape:raise ValueError('Tensor shapes differ')
    if algorithm=='linear':return a.lerp(b,alpha),False
    if algorithm!='slerp':raise ValueError('Unsupported merge algorithm')
    aa,bb,ab=moments(a,b)
    if aa==0 or bb==0:return a.lerp(b,alpha),True
    cosine=max(-1.,min(1.,ab/math.sqrt(aa*bb)))
    if abs(cosine)>.9995:return a.lerp(b,alpha),True
    theta=math.acos(cosine);denominator=math.sin(theta)
    return a*(math.sin((1-alpha)*theta)/denominator)+b*(math.sin(alpha*theta)/denominator),False

def difference(a,b,block=1048576):
    squared=0.;changed=0
    for x,y in zip(a.reshape(-1).split(block),b.reshape(-1).split(block)):
        delta=x.double()-y.double();squared+=delta.square().sum().item();changed+=(x!=y).sum().item()
    return squared,int(changed)
