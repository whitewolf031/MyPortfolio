import boto3

def add_book(books, dynamodb=None):
    if dynamodb is None:
        session = boto3.Session(
            profile_name='dynamodb-user',
            region_name='us-east-1'
        )
    dynamodb = session.resource('dynamodb')

    books_table = dynamodb.Table('Books')
    response = books_table.put_item(
        Item={
        "book_id": 1005,
        "title": "There Was a Country",
        "author": "Chinua Achebe",
        "isbn": "0143124030",
        "year_of_publication": "2012"
    
        }
    )

    
    return response

if __name__ == '__main__':
    book_resp = add_book(books='Books')
    print(book_resp)
