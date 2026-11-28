#include "app.h"
#include "board.h"
#include "debug.h"

int main(void)
{
    SystemCoreClockUpdate();
    Delay_Init();
    Board_Init();
    App_Init();

    while (1)
    {
        App_Process();
    }
}
