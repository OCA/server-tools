> - log only operations triggered by some users (currently it logs all
>   users)
> - log read operations does not work on all data models, need
>   investigation
> - binary fields are compared by size: with a full log rule, a change
>   of a binary field that keeps its size is not logged
